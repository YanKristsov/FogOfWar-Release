"""Portable PNG/WebP libraries and transforms. No map window is needed."""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QImage, QImageWriter

from grid import Grid
from prop_models import MAX_SIZE, Asset, Piece, Props, check_budget
from session import HEADER_LIMIT, Session, ViewState, pack_mask


class PropStorageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder / "Зал.fow"
        self.images = self.folder / "Мебель"
        self.images.mkdir()
        scene = self.folder / "Зал.png"
        self.map = QImage(130, 75, QImage.Format_ARGB32)
        self.map.fill(Qt.gray)
        self.assertTrue(self.map.save(str(scene)))
        mask = QImage(self.map.size(), QImage.Format_ARGB32)
        mask.fill(Qt.transparent)
        mask.setPixelColor(22, 18, Qt.white)
        self.alpha = mask.convertToFormat(QImage.Format_Alpha8)
        camera = ViewState(0, 65, 37.5)
        self.base = Session(scene, self.map.size(), Grid(self.map.rect(), 10),
                            camera, camera, QSize(640, 480), True, False, pack_mask(mask))

    def asset(self, name="Бочка.png", w=39, h=19, solid=False):
        path = self.images / name
        image = QImage(w, h, QImage.Format_ARGB32)
        image.fill(QColor(220, 44, 189, 139))
        if not solid:
            image.setPixelColor(0, 0, Qt.transparent)
            image.setPixelColor(w - 1, h - 1, Qt.white)
        writer = QImageWriter(str(path), path.suffix[1:].lower().encode())
        writer.setQuality(100)
        self.assertTrue(writer.write(image), writer.errorString())
        return Asset.from_path(path)

    def store(self, props):
        replace(self.base, props=props).save(self.path)
        header, payload = self.path.read_bytes().split(b"\n", 1)
        return json.loads(header), payload

    def test_original_bytes_once_and_independent_copies_after_move(self):
        assets = self.asset("Стол.PNG"), self.asset("Стул.WeBp")
        props = Props(assets, (Piece(0, 0, 75, 1), Piece(1, 130, 0, 22.75, 12.345),
                               Piece(0, 56.4, 25.2, MAX_SIZE, 359.99)))
        metadata, payload = self.store(props)
        self.assertEqual(metadata["version"], 2)
        self.assertNotIn("Мебель", json.dumps(metadata, ensure_ascii=False))
        self.assertEqual(payload, self.base.fog + assets[0].data + assets[1].data)

        # The destination contains just the session file and the original map.
        destination = self.folder / "Новая папка"
        destination.mkdir()
        self.base.png.rename(destination / self.base.png.name)
        relocated = self.path.rename(destination / self.path.name)
        for asset in assets:
            (self.images / asset.name).unlink()
        opened = Session.read(relocated)
        self.assertEqual(opened.png, destination / self.base.png.name)
        self.assertEqual(opened.props, props)
        self.assertEqual(opened.mask_for(self.map), self.alpha)
        for asset in opened.props.assets:
            self.assertEqual(asset.image.size(), QSize(39, 19))
            self.assertEqual(asset.image.pixelColor(0, 0).alpha(), 0)
            self.assertEqual(asset.image.pixelColor(1, 1).getRgb(), (220, 44, 189, 139))
            self.assertEqual(asset.image.pixelColor(38, 18), QColor(Qt.white))
        copy = destination / "Копия.fow"
        opened.save(copy)
        self.assertEqual(Session.read(copy).props, props)

    def test_library_without_copies_and_small_webp(self):
        asset = self.asset("Лёд.webp", 3, 3, solid=True)
        self.store(Props((asset,)))
        opened = Session.read(self.path)
        self.assertEqual(opened.props.pieces, ())
        self.assertEqual(opened.props.assets[0].image, asset.image)
        self.assertEqual(opened.props.assets[0].data, (self.images / asset.name).read_bytes())

    def test_large_image_uses_binary_payload_not_header_space(self):
        # A PNG with the Qt writer set to maximum quality is uncompressed.
        asset = self.asset(w=650, h=512)
        self.assertGreater(len(asset.data), HEADER_LIMIT)
        self.store(Props((asset,)))
        self.assertEqual(Session.read(self.path).props.assets, (asset,))

    def test_map_without_imports_retains_v1(self):
        header, payload = self.store(Props())
        self.assertEqual(header["version"], 1)
        self.assertNotIn("props", header)
        self.assertEqual(payload, self.base.fog)
        self.assertEqual(Session.read(self.path), self.base)

    def test_rejects_invalid_stale_or_oversized_assets(self):
        png = self.asset()
        webp = self.asset("Стул.webp")
        for name, data in [(png.name, webp.data), ("Фото.jpg", png.data), ("a.png", b""),
                           ("../a.png", png.data), ("C:\\a.png", png.data),
                           (webp.name, webp.data[:-1]), (png.name, png.data[:-1])]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                Asset.from_bytes(name, data)
        with patch("prop_models.MAX_ASSET_PIXELS", 100), self.assertRaises(ValueError):
            Asset.from_path(self.images / png.name)
        with patch("prop_models.MAX_ASSET_BYTES", 9), self.assertRaises(ValueError):
            Asset.from_path(self.images / webp.name)
        for limit in ("MAX_TOTAL_BYTES", "MAX_TOTAL_PIXELS", "MAX_ASSETS"):
            with self.subTest(limit=limit), patch("prop_models." + limit, 1), self.assertRaises(ValueError):
                check_budget((png, webp))

    def test_rejects_damaged_images_truncation_and_undeclared_bytes(self):
        asset = self.asset()
        self.store(Props((asset,)))
        raw = self.path.read_bytes()
        corrupted = bytearray(raw)
        corrupted[-25] ^= 1
        for content in (raw[:-1], raw + b"!", corrupted):
            self.path.write_bytes(content)
            with self.assertRaises(ValueError):
                Session.read(self.path)

    def test_rejects_bad_blob_lengths_and_piece_fields(self):
        header, payload = self.store(Props((self.asset(),), (Piece(0, 20, 34, 40, 12),)))
        piece = header["props"]["pieces"][0]
        for index, value in [(0, True), (0, 0.0), (0, 1), (0, -1), (1, "4"), (1, 131),
                             (2, -1), (2, 76), (3, 0), (3, MAX_SIZE + 1),
                             (4, -0.5), (4, 360), (4, float("nan")), (4, False)]:
            old = piece[index]
            piece[index] = value
            self.path.write_bytes(json.dumps(header).encode() + b"\n" + payload)
            with self.subTest(index=index, value=value), self.assertRaises(ValueError):
                Session.read(self.path)
            piece[index] = old
        for key, value in [("mask_bytes", 1), ("mask_bytes", True), ("assets", []),
                           ("pieces", None), ("assets", [["a.png", 2**60, 12]])]:
            broken = dict(header, props={**header["props"], key: value})
            self.path.write_bytes(json.dumps(broken).encode() + b"\n" + payload)
            with self.subTest(key=key), self.assertRaises(ValueError):
                Session.read(self.path)

    def test_invalid_edits_do_not_replace_existing_session(self):
        self.base.save(self.path)
        before = self.path.read_bytes()
        broken = Props((), (Piece(0, 0, 0, 10),))
        with self.assertRaises(ValueError):
            replace(self.base, props=broken).save(self.path)
        self.assertEqual(self.path.read_bytes(), before)
