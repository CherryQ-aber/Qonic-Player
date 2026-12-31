"""Independent SDK example. Clicking the menu records only a local counter."""
from qonic_extension_api import Context, Plugin


class Counter:
    release = None

    def register(self, context: Context) -> None:
        self.context = context
        self.path = context.storage.data / "count.txt"
        self.release = context.menu("count", "轻触计数", self.count, icon="grid")

    def activate(self) -> None:
        self.context.status("从主菜单选择「轻触计数」，查看本档案的点击次数。")

    def count(self) -> str:
        try:
            value = int(self.path.read_text("ascii"))
        except FileNotFoundError:
            value = 0
        value += 1
        draft = self.path.with_suffix(".new")
        with draft.open("x", encoding="ascii") as stream:
            stream.write(str(value))
        draft.replace(self.path)
        message = f"本档案已点击 {value} 次"
        self.context.status(message)
        return message

    def deactivate(self) -> None:
        if self.release:
            self.release()
            self.release = None

    def shutdown(self) -> None:
        self.deactivate()


def create() -> Plugin:
    return Counter()
