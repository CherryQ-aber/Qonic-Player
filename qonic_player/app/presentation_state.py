from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from qonic_player.domain.presentation.state import (
    AppSurface,
    ImmersiveInteractionState,
    SurfaceTransitionState,
)


@dataclass(frozen=True, slots=True)
class PresentationSnapshot:
    current_surface: AppSurface
    surface_transition_state: SurfaceTransitionState
    transition_source: AppSurface | None
    transition_id: int
    return_surface: AppSurface | None
    active_context: str | None
    navigation_location: str
    library_detail_type: str
    library_detail_key: str
    library_detail_title: str
    selected_item_type: str
    selected_item_id: str
    presentation_feedback: str
    left_panel: bool
    workspace_context: str | None

    @property
    def workspace_queue(self) -> bool:
        return self.workspace_context == "queue"

    preferred_side: str
    dual_allowed: bool

    @property
    def immersive_interaction_state(self) -> ImmersiveInteractionState:
        if self.active_context is not None:
            return ImmersiveInteractionState.CONTEXT_OPEN
        return ImmersiveInteractionState.CENTERED

    def state_for(self, surface: AppSurface) -> SurfaceTransitionState:
        if surface is self.current_surface:
            return self.surface_transition_state
        if (
            surface is self.transition_source
            and self.surface_transition_state is SurfaceTransitionState.OPENING
        ):
            return SurfaceTransitionState.CLOSING
        return SurfaceTransitionState.CLOSED


PresentationListener = Callable[[PresentationSnapshot], None]


class AppPresentationState:
    """Single application-level owner for content surfaces and scene context."""

    IMMERSIVE_CONTEXTS = frozenset({"lyrics", "queue", "album", "details", "visual"})

    def __init__(self) -> None:
        self._current_surface = AppSurface.HOME
        self._left = False
        self._dual = False
        self._side = "right"
        self._workspace_context = None
        self._settings_origin = AppSurface.HOME
        self._saved_home: tuple[bool, str | None, str] = (False, None, "right")
        self._surface_transition_state = SurfaceTransitionState.OPEN
        self._transition_source: AppSurface | None = None
        self._transition_id = 0
        self._last_stable_surface = AppSurface.HOME
        self._return_surface: AppSurface | None = None
        self._active_context: str | None = None
        self._navigation_location = "player"
        self._library_detail_type = ""
        self._library_detail_key = ""
        self._library_detail_title = ""
        self._selected_item_type = ""
        self._selected_item_id = ""
        self._presentation_feedback = ""
        self._stage_origin = None
        self._listeners: list[PresentationListener] = []

    @property
    def snapshot(self) -> PresentationSnapshot:
        return PresentationSnapshot(
            current_surface=self._current_surface,
            surface_transition_state=self._surface_transition_state,
            transition_source=self._transition_source,
            transition_id=self._transition_id,
            return_surface=self._return_surface,
            # Keep both intents across a narrow resize, expose only usable panels.
            left_panel=self._left and (
                self._dual or not self._active_context or self._side == "left"
            ),
            active_context=self._active_context if (
                self._dual or not self._left or self._side == "right"
            ) else None,
            workspace_context=self._workspace_context,
            preferred_side=self._side,
            dual_allowed=self._dual,
            navigation_location=self._navigation_location,
            library_detail_type=self._library_detail_type,
            library_detail_key=self._library_detail_key,
            library_detail_title=self._library_detail_title,
            selected_item_type=self._selected_item_type,
            selected_item_id=self._selected_item_id,
            presentation_feedback=self._presentation_feedback,
        )

    def add_listener(self, listener: PresentationListener) -> None:
        if listener not in self._listeners:
            self._listeners.append(listener)

    def remove_listener(self, listener: PresentationListener) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    def present_stage(self, entering: bool, *, reduced_motion: bool = False) -> None:
        """Park navigation, leaving the same library model and page alive."""
        if entering:
            self._stage_origin = (
                self._current_surface, self._left, self._active_context, self._side,
                self._settings_origin, self._saved_home, self._return_surface,
                self._workspace_context, self._navigation_location,
            )
            self.clear_stage(reduced_motion=reduced_motion)
        elif self._stage_origin:
            origin = self._stage_origin
            self._stage_origin = None
            # An explicitly opened new workspace wins over the parked task.
            if self._current_surface is not AppSurface.HOME:
                return
            self.request_surface(origin[0], reduced_motion=reduced_motion)
            (_, self._left, self._active_context, self._side,
             self._settings_origin, self._saved_home, self._return_surface,
             self._workspace_context, self._navigation_location) = origin
            self._notify()

    def clear_stage(self, *, reduced_motion: bool = False) -> None:
        self.request_surface(AppSurface.HOME, reduced_motion=reduced_motion)
        self._left = False
        self._active_context = None
        self._workspace_context = None
        self._notify()

    def request_surface(
        self,
        target: AppSurface,
        *,
        reduced_motion: bool = False,
    ) -> int | None:
        if not isinstance(target, AppSurface):
            raise TypeError("target must be an AppSurface")
        if target is self._current_surface:
            return None

        source = self._current_surface
        self._workspace_context = None
        if target is AppSurface.SETTINGS:
            self._settings_origin = source
        if source is AppSurface.HOME:
            self._saved_home = self._left, self._active_context, self._side
            self._left = False
        self._transition_id += 1
        self._current_surface = target
        if target is AppSurface.QUEUE and source is not AppSurface.QUEUE:
            self._return_surface = source
        elif source is AppSurface.QUEUE and target is not AppSurface.QUEUE:
            self._return_surface = None
        if target is not AppSurface.HOME:
            self._active_context = None
        self._presentation_feedback = ""
        if reduced_motion:
            self._surface_transition_state = SurfaceTransitionState.OPEN
            self._transition_source = None
            self._last_stable_surface = target
        else:
            self._surface_transition_state = SurfaceTransitionState.OPENING
            self._transition_source = source
        self._notify()
        return self._transition_id

    def toggle_surface(
        self,
        target: AppSurface,
        *,
        reduced_motion: bool = False,
    ) -> int | None:
        """Toggle a top-level destination against Home.

        The top navigation does not maintain a second selection state: clicking
        the active destination returns to Home, while another destination
        replaces it through the same latest-wins surface transition contract.
        """

        if not isinstance(target, AppSurface):
            raise TypeError("target must be an AppSurface")
        destination = AppSurface.HOME if target is self._current_surface else target
        return self.request_surface(destination, reduced_motion=reduced_motion)

    def complete_transition(self, transition_id: int) -> bool:
        if (
            self._surface_transition_state is not SurfaceTransitionState.OPENING
            or transition_id != self._transition_id
        ):
            return False
        self._surface_transition_state = SurfaceTransitionState.OPEN
        self._transition_source = None
        self._last_stable_surface = self._current_surface
        self._notify()
        return True

    def degrade_animation(self, transition_id: int) -> bool:
        """Settle the accepted target when only its animation has failed."""

        if (
            self._surface_transition_state is not SurfaceTransitionState.OPENING
            or transition_id != self._transition_id
        ):
            return False
        self._surface_transition_state = SurfaceTransitionState.OPEN
        self._transition_source = None
        self._last_stable_surface = self._current_surface
        self._notify()
        return True

    def fail_target_shell(self, transition_id: int, feedback: str) -> bool:
        """Revert only when the requested target shell is unavailable."""

        if (
            self._surface_transition_state is not SurfaceTransitionState.OPENING
            or transition_id != self._transition_id
        ):
            return False
        self._current_surface = self._last_stable_surface
        self._workspace_context = None
        self._left = False
        if self._current_surface is not AppSurface.QUEUE:
            self._return_surface = None
        self._surface_transition_state = SurfaceTransitionState.OPEN
        self._transition_source = None
        self._active_context = None
        self._presentation_feedback = feedback.strip() or "目标界面暂时不可用"
        self._notify()
        return True

    def allow_dual(self, allowed: bool) -> None:
        if self._dual != allowed:
            self._dual = allowed
            self._notify()

    def toggle_left(self, location: str) -> bool:
        if self._current_surface is not AppSurface.HOME or location not in ("player", "playlists"):
            return False
        closing = self.snapshot.left_panel and self._navigation_location == location
        self._left = not closing
        self._side = "right" if closing else "left"
        self._navigation_location = location
        self._clear_library_detail_fields()
        self._notify()
        return True

    def toggle_session_queue(self) -> bool:
        if self._current_surface is AppSurface.HOME:
            return self.open_immersive_context("queue")
        if self._current_surface is AppSurface.QUEUE:
            return self.return_from_context_surface() is not None
        return self.toggle_playback_context("queue")

    def toggle_playback_context(self, name: str) -> bool:
        if name not in ("details", "album", "lyrics", "queue"):
            return False
        if self._current_surface is AppSurface.HOME:
            return self.open_immersive_context(name)
        self._workspace_context = None if name == self._workspace_context else name
        self._notify()
        return True

    def back(self, *, reduced_motion: bool = False) -> bool:
        if self._workspace_context:
            self._workspace_context = None
            self._notify()
            return True
        if self._current_surface is AppSurface.HOME:
            if self.snapshot.left_panel and (
                self._side == "left" or self._active_context is None
            ):
                return self.toggle_left(self._navigation_location)
            return self.close_immersive_context()
        if self._current_surface is AppSurface.QUEUE:
            return self.return_from_context_surface(reduced_motion=reduced_motion) is not None
        target = self._settings_origin if self._current_surface is AppSurface.SETTINGS else AppSurface.HOME
        if target is AppSurface.HOME:
            self._left, self._active_context, self._side = self._saved_home
            # The compact view only hosts songs and playlists. Never clear a
            # full album/artist filter on return just to show a compact panel.
            if self._navigation_location not in ("player", "playlists") or self._library_detail_key:
                self._left = False
        return self.request_surface(target, reduced_motion=reduced_motion) is not None

    def open_immersive_context(self, context: str) -> bool:
        normalized = context.strip().lower()
        if (
            self._current_surface is not AppSurface.HOME
            or normalized not in self.IMMERSIVE_CONTEXTS
        ):
            return False
        if normalized == self.snapshot.active_context:
            self._active_context = None
            self._notify()
            return True
        self._side = "right"
        self._active_context = normalized
        self._notify()
        return True

    def open_home_context(
        self,
        context: str,
        *,
        reduced_motion: bool = False,
    ) -> bool:
        """Open or toggle a Home-owned context from any application surface."""

        normalized = context.strip().lower()
        if normalized not in self.IMMERSIVE_CONTEXTS:
            return False
        if self._current_surface is not AppSurface.HOME:
            self.request_surface(AppSurface.HOME, reduced_motion=reduced_motion)
        return self.open_immersive_context(normalized)

    def close_immersive_context(self) -> bool:
        if self._active_context is None:
            return False
        if self.snapshot.active_context:
            self._active_context = None
        self._notify()
        return True

    def open_queue_surface(self, *, reduced_motion: bool = False) -> int | None:
        return self.request_surface(AppSurface.QUEUE, reduced_motion=reduced_motion)

    def return_from_context_surface(
        self, *, reduced_motion: bool = False
    ) -> int | None:
        if self._current_surface is not AppSurface.QUEUE:
            return None
        target = self._return_surface or AppSurface.HOME
        return self.request_surface(target, reduced_motion=reduced_motion)

    def set_navigation_location(self, location: str) -> bool:
        normalized = location.strip().lower()
        if not normalized:
            raise ValueError("navigation location must not be empty")
        detail_was_open = bool(self._library_detail_key)
        if normalized == self._navigation_location and not detail_was_open:
            return False
        self._navigation_location = normalized
        self._clear_library_detail_fields()
        self._notify()
        return True

    def open_library_detail(
        self,
        section: str,
        detail_type: str,
        detail_key: str,
        detail_title: str,
    ) -> bool:
        normalized_section = section.strip().lower()
        normalized_type = detail_type.strip().lower()
        normalized_key = detail_key.strip()
        normalized_title = detail_title.strip()
        valid_pairs = {
            ("albums", "album"),
            ("artists", "artist"),
            ("folders", "folder"),
        }
        if (
            (normalized_section, normalized_type) not in valid_pairs
            or not normalized_key
            or not normalized_title
        ):
            return False
        if (
            self._navigation_location == normalized_section
            and self._library_detail_type == normalized_type
            and self._library_detail_key == normalized_key
            and self._library_detail_title == normalized_title
        ):
            return False
        self._navigation_location = normalized_section
        self._library_detail_type = normalized_type
        self._library_detail_key = normalized_key
        self._library_detail_title = normalized_title
        self._notify()
        return True

    def close_library_detail(self) -> bool:
        if not self._library_detail_key:
            return False
        self._clear_library_detail_fields()
        self._notify()
        return True

    def set_selected_item(self, item_type: str, item_id: str) -> bool:
        normalized_type = item_type.strip().lower()
        normalized_id = item_id.strip()
        if bool(normalized_type) != bool(normalized_id):
            raise ValueError("selected item type and id must both be present or empty")
        if (
            normalized_type == self._selected_item_type
            and normalized_id == self._selected_item_id
        ):
            return False
        self._selected_item_type = normalized_type
        self._selected_item_id = normalized_id
        self._notify()
        return True

    def clear_selected_item(self) -> bool:
        return self.set_selected_item("", "")

    def clear_feedback(self) -> bool:
        if not self._presentation_feedback:
            return False
        self._presentation_feedback = ""
        self._notify()
        return True

    def _clear_library_detail_fields(self) -> None:
        self._library_detail_type = ""
        self._library_detail_key = ""
        self._library_detail_title = ""

    def _notify(self) -> None:
        snapshot = self.snapshot
        for listener in tuple(self._listeners):
            listener(snapshot)
