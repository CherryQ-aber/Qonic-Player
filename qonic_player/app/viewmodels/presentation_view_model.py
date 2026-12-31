from __future__ import annotations

import logging
from collections.abc import Callable

from PySide6.QtCore import Property, QObject, Signal, Slot

from qonic_player import __version__
from qonic_player.app.viewmodels.extensions import ExtensionModel
from qonic_player.app.presentation_state import AppPresentationState, PresentationSnapshot
from qonic_player.domain.presentation.state import AppSurface

LOGGER = logging.getLogger("qonic_player.presentation.surface")


class PresentationViewModel(QObject):
    """Qt adapter for the application-owned content-surface state machine."""

    panelsChanged = Signal()
    currentSurfaceChanged = Signal()
    surfaceTransitionChanged = Signal()
    activeContextChanged = Signal()
    immersiveInteractionStateChanged = Signal()
    navigationLocationChanged = Signal()
    libraryDetailChanged = Signal()
    selectedItemChanged = Signal()
    presentationFeedbackChanged = Signal()
    reducedMotionChanged = Signal()

    def __init__(
        self,
        state: AppPresentationState,
        reduced_motion_provider: Callable[[], bool] | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._state = state
        self._snapshot = state.snapshot
        self._reduced_motion_provider = reduced_motion_provider or (lambda: False)
        self._reduced_motion = self._read_reduced_motion_preference()
        self._extensions = ExtensionModel(self)
        self._disposed = False
        self._state.add_listener(self._on_state_changed)

    @Property(str, constant=True)
    def productVersion(self) -> str:
        return __version__

    @Property(QObject, constant=True)
    def extensions(self) -> ExtensionModel:
        return self._extensions

    @Property(bool, notify=panelsChanged)
    def leftPanel(self) -> bool:
        return self._snapshot.left_panel

    @Property(bool, notify=panelsChanged)
    def workspaceQueue(self) -> bool:
        return self._snapshot.workspace_queue

    @Property(str, notify=panelsChanged)
    def preferredSide(self) -> str:
        return self._snapshot.preferred_side

    @Slot(bool)
    def allowDual(self, allowed: bool) -> None:
        self._state.allow_dual(allowed)

    @Slot(str, result=bool)
    def toggleLeft(self, location: str) -> bool:
        return self._state.toggle_left(location)

    @Slot(result=bool)
    def toggleSessionQueue(self) -> bool:
        self._extensions.leaveScene()
        return self._state.toggle_session_queue()

    @Slot(result=bool)
    def back(self) -> bool:
        return self._state.back(reduced_motion=self._reduced_motion)

    @Property(str, notify=currentSurfaceChanged)
    def currentSurface(self) -> str:  # noqa: N802
        return self._state.snapshot.current_surface.value

    @Property(str, notify=surfaceTransitionChanged)
    def surfaceTransitionState(self) -> str:  # noqa: N802
        return self._state.snapshot.surface_transition_state.value

    @Property(str, notify=surfaceTransitionChanged)
    def transitionSourceSurface(self) -> str:  # noqa: N802
        source = self._state.snapshot.transition_source
        return source.value if source is not None else ""

    @Property(int, notify=surfaceTransitionChanged)
    def transitionId(self) -> int:  # noqa: N802
        return self._state.snapshot.transition_id

    @Property(str, notify=surfaceTransitionChanged)
    def returnSurface(self) -> str:  # noqa: N802
        target = self._state.snapshot.return_surface
        return target.value if target is not None else ""

    @Property(str, notify=activeContextChanged)
    def activeContext(self) -> str:  # noqa: N802
        return self._state.snapshot.active_context or ""

    @Property(str, notify=panelsChanged)
    def workspaceContext(self) -> str:
        return self._snapshot.workspace_context or ""

    @Property(str, notify=immersiveInteractionStateChanged)
    def immersiveInteractionState(self) -> str:  # noqa: N802
        return self._state.snapshot.immersive_interaction_state.value

    @Property(str, notify=navigationLocationChanged)
    def navigationLocation(self) -> str:  # noqa: N802
        return self._state.snapshot.navigation_location

    @Property(bool, notify=libraryDetailChanged)
    def libraryDetailActive(self) -> bool:  # noqa: N802
        return bool(self._state.snapshot.library_detail_key)

    @Property(str, notify=libraryDetailChanged)
    def libraryDetailType(self) -> str:  # noqa: N802
        return self._state.snapshot.library_detail_type

    @Property(str, notify=libraryDetailChanged)
    def libraryDetailKey(self) -> str:  # noqa: N802
        return self._state.snapshot.library_detail_key

    @Property(str, notify=libraryDetailChanged)
    def libraryDetailTitle(self) -> str:  # noqa: N802
        return self._state.snapshot.library_detail_title

    @Property(str, notify=selectedItemChanged)
    def selectedItemType(self) -> str:  # noqa: N802
        return self._state.snapshot.selected_item_type

    @Property(str, notify=selectedItemChanged)
    def selectedItemId(self) -> str:  # noqa: N802
        return self._state.snapshot.selected_item_id

    @Property(str, notify=presentationFeedbackChanged)
    def presentationFeedback(self) -> str:  # noqa: N802
        return self._state.snapshot.presentation_feedback

    @Property(bool, notify=reducedMotionChanged)
    def reducedMotion(self) -> bool:  # noqa: N802
        return self._reduced_motion

    @Slot(str, result=str)
    def surfaceState(self, surface: str) -> str:  # noqa: N802
        try:
            target = AppSurface(surface.strip().lower())
        except (AttributeError, ValueError):
            return "closed"
        return self._state.snapshot.state_for(target).value

    @Slot(bool)
    def presentStage(self, entering: bool) -> None:
        self._state.present_stage(entering, reduced_motion=self._reduced_motion)

    @Slot()
    def clearStage(self) -> None:
        self._state.clear_stage(reduced_motion=self._reduced_motion)

    @Slot(str, result=bool)
    def openSurface(self, surface: str) -> bool:  # noqa: N802
        try:
            target = AppSurface(surface.strip().lower())
        except (AttributeError, ValueError):
            return False
        return self._request_surface(target)

    @Slot(str, result=bool)
    def toggleSurface(self, surface: str) -> bool:  # noqa: N802
        try:
            target = AppSurface(surface.strip().lower())
        except (AttributeError, ValueError):
            return False
        self.refreshReducedMotion()
        return self._state.toggle_surface(
            target, reduced_motion=self._reduced_motion
        ) is not None

    @Slot(result=bool)
    def openQueueSurface(self) -> bool:  # noqa: N802
        self.refreshReducedMotion()
        return self._state.open_queue_surface(
            reduced_motion=self._reduced_motion
        ) is not None

    @Slot(result=bool)
    def returnFromContextSurface(self) -> bool:  # noqa: N802
        self.refreshReducedMotion()
        return self._state.return_from_context_surface(
            reduced_motion=self._reduced_motion
        ) is not None

    @Slot(int, result=bool)
    def completeSurfaceTransition(self, transition_id: int) -> bool:  # noqa: N802
        return self._state.complete_transition(transition_id)

    @Slot(int, result=bool)
    def reportAnimationFailure(self, transition_id: int) -> bool:  # noqa: N802
        return self._state.degrade_animation(transition_id)

    @Slot(int, str, result=bool)
    def reportTargetSurfaceFailure(self, transition_id: int, message: str) -> bool:  # noqa: N802,E501
        return self._state.fail_target_shell(transition_id, message)

    @Slot(str, result=bool)
    def togglePlaybackContext(self, name: str) -> bool:
        self._extensions.leaveScene()
        return self._state.toggle_playback_context(name)

    @Slot(str, result=bool)
    def openImmersiveContext(self, context: str) -> bool:  # noqa: N802
        self._extensions.leaveScene()
        try:
            return self._state.open_immersive_context(context)
        except AttributeError:
            return False

    @Slot(str, result=bool)
    def openHomeContext(self, context: str) -> bool:  # noqa: N802
        self._extensions.leaveScene()
        self.refreshReducedMotion()
        try:
            return self._state.open_home_context(
                context, reduced_motion=self._reduced_motion
            )
        except AttributeError:
            return False

    @Slot(result=bool)
    def closeImmersiveContext(self) -> bool:  # noqa: N802
        return self._state.close_immersive_context()

    @Slot(result=bool)
    def refreshReducedMotion(self) -> bool:  # noqa: N802
        reduced_motion = self._read_reduced_motion_preference()
        if reduced_motion == self._reduced_motion:
            return False
        self._reduced_motion = reduced_motion
        self.reducedMotionChanged.emit()
        return True

    @Slot(result=bool)
    def clearPresentationFeedback(self) -> bool:  # noqa: N802
        return self._state.clear_feedback()

    @Slot(str, result=bool)
    def setNavigationLocation(self, location: str) -> bool:  # noqa: N802
        try:
            return self._state.set_navigation_location(location)
        except (AttributeError, ValueError):
            return False

    @Slot(str, str, str, str, result=bool)
    def openLibraryDetail(self, section: str, detail_type: str, detail_key: str, detail_title: str) -> bool:  # noqa: N802,E501
        try:
            return self._state.open_library_detail(section, detail_type, detail_key, detail_title)
        except AttributeError:
            return False

    @Slot(result=bool)
    def closeLibraryDetail(self) -> bool:  # noqa: N802
        return self._state.close_library_detail()

    @Slot(str, str, result=bool)
    def setSelectedItem(self, item_type: str, item_id: str) -> bool:  # noqa: N802
        try:
            return self._state.set_selected_item(item_type, item_id)
        except (AttributeError, ValueError):
            return False

    @Slot(result=bool)
    def clearSelectedItem(self) -> bool:  # noqa: N802
        return self._state.clear_selected_item()

    def dispose(self) -> None:
        if self._disposed:
            return
        self._disposed = True
        self._extensions.close()
        self._state.remove_listener(self._on_state_changed)

    def _on_state_changed(self, snapshot: PresentationSnapshot) -> None:
        if self._disposed:
            return
        previous = self._snapshot
        self._snapshot = snapshot
        if (snapshot.left_panel != previous.left_panel
                or snapshot.workspace_context != previous.workspace_context
                or snapshot.preferred_side != previous.preferred_side):
            self.panelsChanged.emit()
        if snapshot.current_surface is not previous.current_surface:
            self.currentSurfaceChanged.emit()
        if (
            snapshot.surface_transition_state is not previous.surface_transition_state
            or snapshot.transition_source is not previous.transition_source
            or snapshot.transition_id != previous.transition_id
            or snapshot.return_surface is not previous.return_surface
        ):
            self.surfaceTransitionChanged.emit()
        if snapshot.active_context != previous.active_context:
            self.activeContextChanged.emit()
        if snapshot.immersive_interaction_state is not previous.immersive_interaction_state:
            self.immersiveInteractionStateChanged.emit()
        if snapshot.navigation_location != previous.navigation_location:
            self.navigationLocationChanged.emit()
        if (
            snapshot.library_detail_type != previous.library_detail_type
            or snapshot.library_detail_key != previous.library_detail_key
            or snapshot.library_detail_title != previous.library_detail_title
        ):
            self.libraryDetailChanged.emit()
        if (
            snapshot.selected_item_type != previous.selected_item_type
            or snapshot.selected_item_id != previous.selected_item_id
        ):
            self.selectedItemChanged.emit()
        if snapshot.presentation_feedback != previous.presentation_feedback:
            self.presentationFeedbackChanged.emit()

    def _request_surface(self, target: AppSurface) -> bool:
        self.refreshReducedMotion()
        return self._state.request_surface(
            target, reduced_motion=self._reduced_motion
        ) is not None

    def _read_reduced_motion_preference(self) -> bool:
        try:
            return bool(self._reduced_motion_provider())
        except Exception:
            LOGGER.warning("Could not read reduced-motion preference", exc_info=True)
            return False
