import sys,unittest,zipfile,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'collector'))
from geocode_lots import parse_lot,lots

class Lots(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(parse_lot('RUA DAS ROSAS, N. SN, LT 06, QD 045'),('RUA DAS ROSAS','45','6'))
        self.assertEqual(parse_lot('AV. DAS ROSAS, N. S/N, QD 45 LT 06'),('AVENIDA DAS ROSAS','45','6'))
        self.assertIsNone(parse_lot('RUA A, N. SN, LT 23 A, QD 1'))
        self.assertIsNone(parse_lot('RUA A, N. 100, LT 23, QD 1'))
    def test_primary_block(self):
        self.assertEqual(parse_lot('QUADRA 07, N. SN, LT 13, APTO 102'),('QUADRA 7','7','13'))
        self.assertIsNone(parse_lot('QUADRA 7, N. SN, LT 03 QD 22'))
    def test_lots(self):
        p=dict(city='Cidade',district='Centro',address='RUA A, N. SN, LT 23, QD 1',status='revisar')
        cities=[dict(nome='Cidade',codigo_uf=52,codigo_ibge=5200000)]
        with tempfile.TemporaryDirectory() as d:
            f=str(Path(d)/'52_GO.zip')
            r=['']*28
            r[2]='5200000';r[9:13]=['CENTRO','RUA','','A'];r[15:19]=['QUADRA','01','LOTE','23'];r[25:28]=['-16','-49','1']
            with zipfile.ZipFile(f,'w') as z:z.writestr('go.csv',';'.join(r))
            self.assertEqual(len(lots([p],cities,f)),1)
            self.assertFalse(lots([dict(p,district='Vila')],cities,f))
            with zipfile.ZipFile(f,'w') as z:z.writestr('go.csv',';'.join(r)+'\n'+';'.join(r).replace('-16','-17'))
            self.assertFalse(lots([p],cities,f))
