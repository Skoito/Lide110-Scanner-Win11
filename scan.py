"""Scanner WIA + post-processing (untuk CanoScan LiDE 110 / scanner WIA lain).

Jalankan:  python app.py            -> buka aplikasi
           python scan.py --selftest -> cek fungsi processing
"""
import os
import sys
import tempfile

import cv2
import numpy as np

WIA_FORMAT_BMP = "{B96B3CAB-0728-11D3-9D7B-0000F81EF32E}"
# WIA item property IDs
P_INTENT, P_XRES, P_YRES, P_XEXT, P_YEXT = 6146, 6147, 6148, 6151, 6152


# ---------------------------------------------------------------- scanning
def list_scanners():
    import win32com.client
    dm = win32com.client.Dispatch("WIA.DeviceManager")
    return [(d.Properties("Name").Value, d) for d in dm.DeviceInfos if d.Type == 1]


def _set(props, pid, value):
    for p in props:
        if p.PropertyID == pid:
            p.Value = value
            return p


# paper sizes in mm (width, height); paper is placed in the top-left corner of the glass
PAPERS = {"A4": (210, 297), "A5": (148, 210), "Letter": (216, 279), "Auto": None}


def crop_paper(img, paper, dpi):
    """Keep only the paper-size area from the top-left corner (where the glass alignment mark is)."""
    size = PAPERS.get(paper)
    if not size:
        return img
    w, h = (round((mm - 1) / 25.4 * dpi) for mm in size)  # 1 mm inset hides the paper-edge shadow
    return img[:h, :w]


def scan(device_info, dpi=300):
    """Scan full flatbed -> BGR numpy image."""
    dev = device_info.Connect()
    item = dev.Items[1]
    props = item.Properties
    _set(props, P_INTENT, 1)  # 1 = color
    _set(props, P_XRES, dpi)
    _set(props, P_YRES, dpi)
    for pid in (P_XEXT, P_YEXT):  # resolution change doesn't always reset extent -> force full bed
        for p in props:
            if p.PropertyID == pid:
                try:
                    p.Value = p.SubTypeMax
                except Exception:
                    pass
    img = item.Transfer(WIA_FORMAT_BMP)
    path = os.path.join(tempfile.gettempdir(), "wia_scan.bmp")
    if os.path.exists(path):
        os.remove(path)
    img.SaveFile(path)
    return cv2.imread(path)


# ---------------------------------------------------------------- processing
def auto_levels(img, low=0.5, high=99.5):
    """Stretch each channel by percentiles: fixes the dull/grey look and color cast."""
    out = np.empty_like(img)
    for c in range(3):
        lo, hi = np.percentile(img[..., c], (low, high))
        out[..., c] = np.clip((img[..., c].astype(np.float32) - lo) * 255.0 / max(hi - lo, 1), 0, 255)
    return out


def sharpen(img, amount=0.8, sigma=1.5):
    blur = cv2.GaussianBlur(img, (0, 0), sigma)
    return cv2.addWeighted(img, 1 + amount, blur, -amount, 0)


def auto_crop(img, margin=10):
    """Crop to whatever lies on the scanner bed. Returns original if nothing found."""
    gray = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    H, W = gray.shape
    # lid brightness = median of a thin band just inside the image border (outermost px are dark frame)
    o, t = max(2, min(H, W) // 100), max(4, min(H, W) // 50)
    band = np.concatenate([gray[o:t].ravel(), gray[-t:-o].ravel(), gray[:, o:t].ravel(), gray[:, -t:-o].ravel()])
    if np.percentile(band, 10) < 90:  # lid open / dark backing: paper edge is clear
        return _crop_on_dark(img, gray)
    thr = float(np.median(band)) - 15
    mask = (gray < thr).astype(np.uint8) * 255
    mask[:o], mask[-o:], mask[:, :o], mask[:, -o:] = 0, 0, 0, 0
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))  # drop dust specks
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))
    pts = cv2.findNonZero(mask)
    if pts is None:
        return img
    x, y, w, h = cv2.boundingRect(pts)
    if w * h < 0.02 * H * W:  # too small = probably dust
        return img
    return img[max(0, y - margin):min(H, y + h + margin), max(0, x - margin):min(W, x + w + margin)]


def _crop_on_dark(img, gray, inset=4):
    """Cut out the bright paper from a dark background, straightening it if it lies tilted."""
    mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    cnts = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    if not cnts:
        return img
    c = max(cnts, key=cv2.contourArea)
    if cv2.contourArea(c) < 0.02 * gray.size:
        return img
    box = cv2.boxPoints(cv2.minAreaRect(c))
    s, d = box.sum(1), np.diff(box, axis=1).ravel()  # d = y - x
    tl, br, tr, bl = box[s.argmin()], box[s.argmax()], box[d.argmin()], box[d.argmax()]
    w, h = int(np.linalg.norm(tr - tl)), int(np.linalg.norm(bl - tl))
    M = cv2.getPerspectiveTransform(np.float32([tl, tr, br, bl]), np.float32([[0, 0], [w, 0], [w, h], [0, h]]))
    out = cv2.warpPerspective(img, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return out[inset:-inset, inset:-inset] if min(out.shape[:2]) > 4 * inset else out


def deskew(img):
    """Straighten text that's slightly rotated (max ±10°)."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    pts = cv2.findNonZero(ink)
    if pts is None or len(pts) < 100:
        return img
    angle = cv2.minAreaRect(pts)[2]
    if angle > 45:
        angle -= 90
    if abs(angle) < 0.3 or abs(angle) > 10:
        return img
    H, W = img.shape[:2]
    M = cv2.getRotationMatrix2D((W / 2, H / 2), angle, 1.0)
    return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))


def whiten_background(img):
    """Divide by estimated paper background: paper becomes pure white, shadows/yellowing gone."""
    k = max(31, (min(img.shape[:2]) // 20) | 1)
    bg = cv2.morphologyEx(img, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (k, k)))
    bg = cv2.GaussianBlur(bg, (0, 0), k / 4)
    out = cv2.divide(img, bg, scale=255)
    return auto_levels(out, 1, 99.9)


def process(img, mode, crop=True):
    if crop:
        img = auto_crop(img)
    if mode == "Foto":
        img = auto_levels(img)
        img = cv2.fastNlMeansDenoisingColored(img, None, 3, 3, 7, 21)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.float32)
        hsv[..., 1] = np.clip(hsv[..., 1] * 1.15, 0, 255)  # slight saturation boost
        img = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
        return sharpen(img, 0.6, 1.2)
    img = deskew(img)
    img = whiten_background(img)
    if mode == "Dokumen":
        return sharpen(img, 1.0, 1.0)
    # Hitam-Putih
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    bw = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)
    return cv2.cvtColor(bw, cv2.COLOR_GRAY2BGR)


def save(imgs, path, dpi):
    """PDF: all pages in one file. JPG/PNG: one image (first in list)."""
    from PIL import Image
    pils = [Image.fromarray(cv2.cvtColor(i, cv2.COLOR_BGR2RGB)) for i in imgs]
    if path.lower().endswith(".pdf"):
        pils[0].save(path, resolution=dpi, save_all=True, append_images=pils[1:])
        return
    kw = {"dpi": (dpi, dpi)}
    if path.lower().endswith((".jpg", ".jpeg")):
        kw["quality"] = 92
    pils[0].save(path, **kw)


def selftest():
    # synthetic dull, yellowish, tilted "document" on white bed
    bed = np.full((1200, 900, 3), 250, np.uint8)
    page = np.full((900, 650, 3), (170, 200, 215), np.uint8)  # yellowish grey paper
    for i in range(12):
        cv2.putText(page, "Lorem ipsum dolor sit", (40, 70 + i * 65), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (90, 90, 90), 2)
    M = cv2.getRotationMatrix2D((325, 450), 3, 1)
    page = cv2.warpAffine(page, M, (650, 900), borderValue=(250, 250, 250))
    bed[150:1050, 125:775] = page
    doc = process(bed, "Dokumen")
    assert doc.shape[0] < bed.shape[0] and doc.shape[1] < bed.shape[1], "auto crop failed"
    gray = cv2.cvtColor(doc, cv2.COLOR_BGR2GRAY)
    assert np.median(gray) > 240, f"background not white: {np.median(gray)}"
    assert gray.min() < 60, "text lost contrast"
    bw = process(bed, "Hitam-Putih")
    assert set(np.unique(bw)) <= {0, 255}
    foto = process(bed, "Foto")
    assert foto.dtype == np.uint8
    # lid open: tilted paper on dark background -> straight crop with no dark corners
    for tilt in (6, -6):
        dark = np.full((1400, 1100, 3), 25, np.uint8)
        paper = np.full((800, 560, 3), 235, np.uint8)
        cv2.putText(paper, "TOP", (40, 90), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 0, 0), 4)
        dark[300:1100, 270:830] = paper
        M = cv2.getRotationMatrix2D((550, 700), tilt, 1)
        dark = cv2.warpAffine(dark, M, (1100, 1400), borderValue=(25, 25, 25))
        cut = auto_crop(dark)
        h, w = cut.shape[:2]
        assert abs(h - 800) < 20 and abs(w - 560) < 20, f"tilt {tilt}: size {w}x{h}"
        g = cv2.cvtColor(cut, cv2.COLOR_BGR2GRAY)
        assert min(g[:5, :5].min(), g[:5, -5:].min(), g[-5:, :5].min(), g[-5:, -5:].min()) > 200, f"tilt {tilt}: dark corners"
        assert g[:h // 4, :w // 2].min() < 60, f"tilt {tilt}: 'TOP' text should stay top-left (wrong rotation)"
    pdf = os.path.join(tempfile.gettempdir(), "selftest.pdf")
    save([doc, bw, foto], pdf, 150)
    import re
    with open(pdf, "rb") as f:
        assert len(re.findall(rb"/Type\s*/Page\b", f.read())) == 3, "PDF should have 3 pages"
    cv2.imwrite(os.path.join(tempfile.gettempdir(), "selftest_in.png"), bed)
    cv2.imwrite(os.path.join(tempfile.gettempdir(), "selftest_doc.png"), doc)
    print("selftest OK")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        import app
        app.main()
