#!/usr/bin/env python3
"""Test mapa_matrik.py a záložní cesty v `mapa_knihy.py rok` bez sítě (odpovědi mapy jsou podstrčené).

Spuštění: python3 -I tests/test_mapa_matrik.py
"""
import contextlib, io, json, os, sys, tempfile, unittest
from unittest import mock

TESTS = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(TESTS), "skills", "rodokmen-plus", "tools")
sys.path.insert(0, TOOLS)
import mapa_matrik  # noqa: E402
import mapa_knihy  # noqa: E402

KNIHA = {
    "signature": "Lhota 3", "url": "https://ebadatelna.soapraha.cz/pages/MatrikaPage/matrikaId/1234",
    "order": "by_village",
    "points": [
        {"scan": 10, "type": "N", "year": 1800, "place": "Lhota"},
        {"scan": 30, "type": "N", "year": 1810, "place": "Lhota"},
        {"scan": 31, "type": "O", "year": 1810, "place": "Lhota"},
        {"scan": 60, "type": "N", "year": 1801, "year_to": 1803, "place": "Dub"},
    ],
}


class AdresySvazku(unittest.TestCase):
    def test_archivy(self):
        k = mapa_matrik.kniha_z_url
        self.assertEqual(k("https://ebadatelna.soapraha.cz/pages/MatrikaPage/matrikaId/5866"), ("soa-praha", "5866"))
        self.assertEqual(k("https://ebadatelna.soapraha.cz/d/5866/12"), ("soa-praha", "5866"))
        self.assertEqual(k("https://www.portafontium.eu/register/soap-kt/albrechtice-11"), ("soa-plzen", "albrechtice-11"))
        self.assertEqual(k("https://aron.vychodoceskearchivy.cz/apu/002DAB6E-B678-4D6C-951D-88B48A88A844"),
                         ("soa-zamrsk", "002dab6e-b678-4d6c-951d-88b48a88a844"))
        self.assertEqual(k("https://www.mza.cz/actapublica/matrika/detail/10013"), ("mza-brno", "10013"))
        self.assertEqual(k("https://digi.ceskearchivy.cz/10275"), ("soa-trebon", "10275"))
        self.assertEqual(k("https://katalog.ahmp.cz/pragapublica/permalink?xid=0091d6246fac4ee687f89b3b02b908ed"),
                         ("ahmp", "0091D6246FAC4EE687F89B3B02B908ED"))
        self.assertIsNone(k("https://example.org/kniha/1"))

    def test_slug(self):
        self.assertEqual(mapa_matrik.slug("Nová Ves u Žďáru"), "nova-ves-u-zdaru")
        self.assertEqual(mapa_matrik.slug("Wisła"), "wisla")


class Odhad(unittest.TestCase):
    def test_primo_z_bodu(self):
        self.assertEqual(mapa_matrik.odhad(mapa_matrik.body_pro(KNIHA, "N"), 1802)[:2], (60, 60))

    def test_po_vsich(self):
        pts = mapa_matrik.body_pro(KNIHA, "N", "Lhota")
        od, do, jak = mapa_matrik.odhad(pts, 1805)
        self.assertEqual((od, do), (20, 20))
        self.assertIn("odhad mezi", jak)

    def test_mimo_body(self):
        self.assertIsNone(mapa_matrik.odhad(mapa_matrik.body_pro(KNIHA, "N", "Lhota"), 1790))


class MapaKnihyRok(unittest.TestCase):
    def spust(self, svazky, mapa):
        with tempfile.TemporaryDirectory() as d:
            cesta = os.path.join(d, "svazky.json")
            with open(cesta, "w", encoding="utf-8") as f:
                json.dump(svazky, f)
            out = io.StringIO()
            with mock.patch.object(mapa_matrik, "svazek_z_url", return_value=mapa), contextlib.redirect_stdout(out):
                mapa_knihy.rok_main(["k1", "1805"], cesta)
            return out.getvalue()

    def test_vlastni_kotva_ma_prednost(self):
        out = self.spust({"k1": {"url": KNIHA["url"], "orientace": {"roky": {"1805": 7}}}}, KNIHA)
        self.assertIn("snímek 7", out)
        self.assertNotIn("Mapa matrik", out)

    def test_bez_kotvy_z_mapy(self):
        out = self.spust({"k1": {"url": KNIHA["url"]}}, KNIHA)
        self.assertIn("Mapa matrik (Lhota 3)", out)
        self.assertIn("ověř na snímku", out.lower())

    def test_mapa_nic_nevi(self):
        with self.assertRaises(SystemExit):
            self.spust({"k1": {"url": KNIHA["url"]}}, None)


if __name__ == "__main__":
    unittest.main()
