import numpy as np
from osgeo import gdal
import os

def process_images(A, B, opt, outdir):

    ref_a = gdal.Open(A)
    ref_b = gdal.Open(B)

    a = ref_a.ReadAsArray().astype(float)
    b = ref_b.ReadAsArray().astype(float)

    if a.ndim == 3: a = a[0]
    if b.ndim == 3: b = b[0]

    # どちらか小さいほう（ピクセル数が少ないほう）に合わせてリサンプリング
    if a.shape != b.shape:
        ha, wa = a.shape
        hb, wb = b.shape
        if (ha * wa) <= (hb * wb):
            ref = ref_a
            tmp = gdal.GetDriverByName("MEM").Create("", wa, ha, 1, gdal.GDT_Float64)
            tmp.SetGeoTransform(ref_a.GetGeoTransform())
            tmp.SetProjection(ref_a.GetProjection())
            gdal.ReprojectImage(ref_b, tmp,
                                ref_b.GetProjection(), ref_a.GetProjection(),
                                gdal.GRA_Bilinear)
            b = tmp.ReadAsArray().astype(float)
            tmp = None
        else:
            ref = ref_b
            tmp = gdal.GetDriverByName("MEM").Create("", wb, hb, 1, gdal.GDT_Float64)
            tmp.SetGeoTransform(ref_b.GetGeoTransform())
            tmp.SetProjection(ref_b.GetProjection())
            gdal.ReprojectImage(ref_a, tmp,
                                ref_a.GetProjection(), ref_b.GetProjection(),
                                gdal.GRA_Bilinear)
            a = tmp.ReadAsArray().astype(float)
            tmp = None
    else:
        ref = ref_a

    # ① 共通スケールで正規化（絶対的な輝度差を保持）
    vmin = min(a.min(), b.min())
    vmax = max(a.max(), b.max())
    a = (a - vmin) / (vmax - vmin + 1e-6)
    b = (b - vmin) / (vmax - vmin + 1e-6)

    def save(path, r, g, b_band, alpha=None):
        n_bands = 4 if alpha is not None else 3
        drv = gdal.GetDriverByName("GTiff")
        o = drv.Create(path, r.shape[1], r.shape[0], n_bands, gdal.GDT_Byte)
        o.SetGeoTransform(ref.GetGeoTransform())
        o.SetProjection(ref.GetProjection())
        o.GetRasterBand(1).WriteArray((r*255).astype(np.uint8))
        o.GetRasterBand(2).WriteArray((g*255).astype(np.uint8))
        o.GetRasterBand(3).WriteArray((b_band*255).astype(np.uint8))
        if alpha is not None:
            o.GetRasterBand(4).WriteArray((alpha*255).astype(np.uint8))
        o = None

    def unique_path(basename):
        p = os.path.join(outdir, f"{basename}.tif")
        if not os.path.exists(p):
            return p
        n = 2
        while True:
            p = os.path.join(outdir, f"{basename}_{n}.tif")
            if not os.path.exists(p):
                return p
            n += 1

    out = {}

    if opt["cm"]:
        p = unique_path("cm")
        save(p, b, a, (a+b)/2)
        out["CM"] = p

    if opt["diff"]:
        d = np.abs(a - b)

        # ② 差分を 0〜1 に伸ばす
        d_norm = d / (d.max() + 1e-6)

        # ③ CMYカラーマップ
        #   変化なし(0) → 透明
        #   変化小(0〜0.5) → シアン(0,1,1) にフェード
        #   変化中(0.5)   → イエロー(1,1,0)
        #   変化大(1.0)   → マゼンタ(1,0,1)
        #
        #  0.0〜0.5: シアン→イエロー
        #    R: 0 → 1
        #    G: 1 → 1
        #    B: 1 → 0
        #  0.5〜1.0: イエロー→マゼンタ
        #    R: 1 → 1
        #    G: 1 → 0
        #    B: 0 → 1

        t = d_norm  # 0〜1

        r_ch = np.where(t < 0.5, t * 2,          np.ones_like(t))
        g_ch = np.where(t < 0.5, np.ones_like(t), 1 - (t - 0.5) * 2)
        b_ch = np.where(t < 0.5, 1 - t * 2,      (t - 0.5) * 2)

        # アルファ：差分がない画素は透明、あるほど不透明
        alpha = d_norm

        p = unique_path("diff")
        save(p, r_ch, g_ch, b_ch, alpha=alpha)
        out["Diff"] = p

    return out
