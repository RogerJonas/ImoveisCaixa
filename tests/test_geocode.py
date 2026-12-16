import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'collector'))
from geocode import parse,norm
class GeoTest(unittest.TestCase):
    def test_accent(self):
        self.assertEqual(norm('São João'), 'SAO JOAO')
    def test_building(self):
        self.assertEqual(parse('R. São Firmino, N. 602, Apto 101'), ('RUA SAO FIRMINO','602'))
    def test_missing(self):
        for s in ['Rua A, N. 0','Rua A, S/N','Quadra 15 Lote 08','Rua A, N. 123B']:
            self.assertIsNone(parse(s))
