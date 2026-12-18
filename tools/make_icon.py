"""生成 GW2 Music 应用图标。

图标为暖色圆角方块上的奶油色竖琴剪影，与界面的 Claude 风格配色一致。
输出：
    - assets/icon.png：窗口图标；
    - assets/icon.ico：Windows 可执行文件图标（多尺寸，PNG 压缩）。

运行:
    .venv\\Scripts\\python.exe tools/make_icon.py
"""

from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import (  # noqa: E402
    QColor,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)

# 画布尺寸，所有坐标都按 1024x1024 设计，再按目标尺寸缩放。
_CANVAS = 1024
_BACKGROUND_TOP = QColor("#D4744F")
_BACKGROUND_BOTTOM = QColor("#B9532F")
_FOREGROUND = QColor("#FFF6EA")
_STRING_COLOR = QColor(255, 246, 234, 200)


def _draw_harp(painter: QPainter, scale: float, size: int) -> None:
    """绘制竖琴剪影。

    Args:
        painter: 已经缩放到目标尺寸的画笔。
        scale: 目标尺寸相对 1024 画布的比例。
        size: 目标图标边长。
    """
    # 线宽按 1024 画布设计；小图标至少保留物理像素宽度，避免轮廓消失。
    frame_width = max(58.0, 1.5 / scale)
    cap = Qt.PenCapStyle.RoundCap
    join = Qt.PenJoinStyle.RoundJoin
    frame_pen = QPen(_FOREGROUND, frame_width, Qt.PenStyle.SolidLine, cap, join)

    # 琴柱：左侧略向外弯的立柱。
    pillar = QPainterPath(QPointF(335, 285))
    pillar.cubicTo(QPointF(298, 450), QPointF(298, 650), QPointF(338, 785))

    # 琴颈：从琴柱顶部向右下方弯曲。
    neck = QPainterPath(QPointF(335, 285))
    neck.cubicTo(QPointF(470, 195), QPointF(635, 255), QPointF(718, 430))

    # 共鸣板：从琴颈末端斜向左下。
    soundboard = QPainterPath(QPointF(718, 430))
    soundboard.lineTo(QPointF(445, 770))

    # 底座：连接琴柱底部和共鸣板底部。
    base = QPainterPath(QPointF(338, 785))
    base.cubicTo(QPointF(372, 806), QPointF(412, 794), QPointF(445, 770))

    # 琴弦画在框体下面，端点被框体遮住。
    if size >= 28:
        string_width = max(17.0, 0.9 / scale)
        painter.setPen(
            QPen(_STRING_COLOR, string_width, Qt.PenStyle.SolidLine, cap, join)
        )
        for string_x in (465, 512, 559, 606, 653):
            neck_point = _point_at_x(neck, string_x)
            if neck_point is None:
                continue
            soundboard_y = 430 + (718 - string_x) * 340 / 273
            painter.drawLine(
                QPointF(string_x, neck_point.y()),
                QPointF(string_x, soundboard_y),
            )

    painter.setPen(frame_pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for path in (pillar, neck, soundboard, base):
        painter.drawPath(path)


def _point_at_x(path: QPainterPath, target_x: float) -> QPointF | None:
    """在路径上找到最接近指定横坐标的点。

    Args:
        path: 需要采样的路径。
        target_x: 目标横坐标。

    Returns:
        路径上的点；路径为空时返回 None。
    """
    if path.isEmpty():
        return None
    best_point = path.pointAtPercent(0.0)
    best_distance = abs(best_point.x() - target_x)
    for step in range(1, 201):
        point = path.pointAtPercent(step / 200)
        distance = abs(point.x() - target_x)
        if distance < best_distance:
            best_point = point
            best_distance = distance
    return best_point


def render_icon(size: int) -> QImage:
    """渲染指定尺寸的图标。

    Args:
        size: 图标边长（像素）。

    Returns:
        ARGB32 图标图像。
    """
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)

    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    scale = size / _CANVAS
    painter.scale(scale, scale)

    # 圆角方块背景，边距和圆角都按 1024 画布设计。
    background = QRectF(72, 72, 880, 880)
    gradient = QLinearGradient(background.topLeft(), background.bottomRight())
    gradient.setColorAt(0.0, _BACKGROUND_TOP)
    gradient.setColorAt(1.0, _BACKGROUND_BOTTOM)
    background_path = QPainterPath()
    background_path.addRoundedRect(background, 208, 208)
    painter.fillPath(background_path, gradient)

    # 竖琴整体略微放大，让小尺寸图标里的轮廓更醒目。
    painter.translate(512, 512)
    painter.scale(1.08, 1.08)
    painter.translate(-512, -512)
    _draw_harp(painter, scale, size)
    painter.end()
    return image


def _png_bytes(image: QImage) -> bytes:
    """把 QImage 编码为 PNG 字节。

    Args:
        image: 图像。

    Returns:
        PNG 字节数据。
    """
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise RuntimeError("PNG 编码失败")
    buffer.close()
    return bytes(data)


def write_ico(images: dict[int, QImage], path: Path) -> None:
    """写出多尺寸 ICO 文件。

    Args:
        images: 尺寸到图像的映射。
        path: 输出路径。
    """
    entries = sorted(images.items())
    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    directory = bytearray()
    blobs = bytearray()
    for size, image in entries:
        png = _png_bytes(image)
        # ICO 中 256 用 0 表示。
        dimension = 0 if size >= 256 else size
        directory += struct.pack(
            "<BBBBHHII",
            dimension,
            dimension,
            0,
            0,
            1,
            32,
            len(png),
            offset,
        )
        blobs += png
        offset += len(png)
    path.write_bytes(header + directory + blobs)


def main() -> int:
    """生成 PNG 和 ICO 图标。

    Returns:
        进程退出码。
    """
    application = QGuiApplication.instance() or QGuiApplication([sys.argv[0]])
    assets_dir = _PROJECT_ROOT / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    window_icon = render_icon(512)
    png_path = assets_dir / "icon.png"
    if not window_icon.save(str(png_path), "PNG"):
        print(f"错误: 无法保存 {png_path}", file=sys.stderr)
        return 1

    ico_sizes = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
    ico_path = assets_dir / "icon.ico"
    write_ico({size: render_icon(size) for size in ico_sizes}, ico_path)

    print(f"已生成 {png_path} (512x512)")
    print(f"已生成 {ico_path} ({len(ico_sizes)} 个尺寸)")
    del application
    return 0


if __name__ == "__main__":
    raise SystemExit(main())