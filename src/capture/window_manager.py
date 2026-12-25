# src/capture/window_manager.py
"""macOSのウィンドウ一覧取得と管理"""

from typing import TypedDict
import Quartz
from AppKit import NSWorkspace, NSApplicationActivateIgnoringOtherApps


class WindowBounds(TypedDict):
    x: int
    y: int
    width: int
    height: int


class WindowInfo(TypedDict):
    id: int
    name: str
    owner: str
    pid: int
    bounds: WindowBounds


class WindowManager:
    """macOSのウィンドウを管理するクラス"""

    TITLEBAR_HEIGHT = 28  # macOSの標準タイトルバー高さ

    def get_window_list(self) -> list[WindowInfo]:
        """表示中のウィンドウ一覧を取得"""
        windows = []
        window_list = Quartz.CGWindowListCopyWindowInfo(
            Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
            Quartz.kCGNullWindowID
        )

        for window in window_list:
            # 通常のウィンドウのみ（メニューバーやドックを除外）
            if window.get(Quartz.kCGWindowLayer, 0) != 0:
                continue
            info = self._to_window_info(window)
            if info is not None:
                windows.append(info)

        return windows

    def get_window_by_id(self, window_id: int) -> WindowInfo | None:
        """ウィンドウIDから現在の位置・大きさを取り直す。見つからなければ None"""
        window_list = Quartz.CGWindowListCopyWindowInfo(
            Quartz.kCGWindowListOptionIncludingWindow, window_id
        ) or []
        for window in window_list:
            if window.get(Quartz.kCGWindowNumber, 0) == window_id:
                return self._to_window_info(window)
        return None

    def frontmost_pid(self) -> int | None:
        """いま前面にあるアプリのPID"""
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        return app.processIdentifier() if app is not None else None

    def frontmost_window_id(self, pid: int) -> int | None:
        """指定アプリの通常ウィンドウのうち、いちばん手前にあるもののID

        CGWindowList は手前から奥の順に並ぶ。透明なウィンドウは数えない。
        """
        window_list = Quartz.CGWindowListCopyWindowInfo(
            Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
            Quartz.kCGNullWindowID
        ) or []
        for window in window_list:
            if window.get(Quartz.kCGWindowOwnerPID, 0) != pid:
                continue
            if window.get(Quartz.kCGWindowLayer, 0) != 0:
                continue
            if window.get(Quartz.kCGWindowAlpha, 1.0) == 0:
                continue
            return window.get(Quartz.kCGWindowNumber, 0)
        return None

    @staticmethod
    def _to_window_info(window) -> WindowInfo | None:
        """CGWindowList の1件を WindowInfo にする。名前も所有者も無ければ None"""
        name = window.get(Quartz.kCGWindowName, "")
        owner = window.get(Quartz.kCGWindowOwnerName, "")
        if not name and not owner:
            return None
        bounds = window.get(Quartz.kCGWindowBounds, {})
        return WindowInfo(
            id=window.get(Quartz.kCGWindowNumber, 0),
            name=name or "(無題)",
            owner=owner,
            pid=window.get(Quartz.kCGWindowOwnerPID, 0),
            bounds=WindowBounds(
                x=int(bounds.get("X", 0)),
                y=int(bounds.get("Y", 0)),
                width=int(bounds.get("Width", 0)),
                height=int(bounds.get("Height", 0)),
            ),
        )

    def get_content_bounds(self, bounds: WindowBounds) -> WindowBounds:
        """タイトルバーを除いたコンテンツ領域を計算"""
        return WindowBounds(
            x=bounds["x"],
            y=bounds["y"] + self.TITLEBAR_HEIGHT,
            width=bounds["width"],
            height=bounds["height"] - self.TITLEBAR_HEIGHT,
        )

    def bring_to_front(self, pid: int) -> bool:
        """指定PIDのアプリをフォアグラウンドに移動"""
        apps = NSWorkspace.sharedWorkspace().runningApplications()
        for app in apps:
            if app.processIdentifier() == pid:
                return app.activateWithOptions_(
                    NSApplicationActivateIgnoringOtherApps
                )
        return False
