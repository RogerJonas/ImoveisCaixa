import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'collector'))
from publish_catalog import parse_csv,clean,Publisher

CSV = """Lista de imóveis - TESTE SINTÉTICO SEM IMÓVEL REAL
Nº do imóvel;UF;Cidade;Bairro;Endereço;Preço;Valor de avaliação;Desconto;Descrição;Modalidade de venda;Link de acesso
1234567890;SC;Cidade Teste;Bairro;Rua Teste;1.234,50;2.000,00;38,275;Casa 2 quartos 50 m² privativa;Venda Online;
"""
class TestImport(unittest.TestCase):
    def test_parse(self):
        records,invalid=parse_csv(CSV,'Lista_imoveis_SC.csv','SC')
        row=records[0]
        self.assertEqual(invalid,0)
        self.assertEqual(row['price'],1234.5)
        self.assertEqual(row['valuation'],2000)
        self.assertEqual(row['rooms'],2)
        self.assertEqual(row['area'],50)
        self.assertEqual(row['uf'],'SC')
        self.assertNotIn('details',row)
        self.assertNotIn('photos',row)
    def test_private_fields_rejected(self):
        row=clean({'raw':'1234567890','city':'Teste','uf':'SC','price':100,'notes':'privado','favorite':True,'documents':{'matricula':'https://evil.example/doc.pdf'},'photos':['https://evil.example/photo.jpg'],'details':{'matricula':'123','nota':'privada'}},enriched=True)
        self.assertNotIn('notes',row)
        self.assertNotIn('favorite',row)
        self.assertNotIn('documents',row)
        self.assertNotIn('photos',row)
        self.assertEqual(row['details'],{'matricula':'123'})
    def test_publishable_refused(self):
        with self.assertRaises(ValueError):
            Publisher('https://test.supabase.co','sb_publishable_abc')
    def test_grouped_writes(self):
        class Fake(Publisher):
            def __init__(self):self.calls=[]
            def upsert(self,table,rows,conflict):self.calls.append((table,rows,conflict))
        fake=Fake()
        data,_=parse_csv(CSV,'Lista_imoveis_SC.csv','SC')
        fake.publish(data,0)
        self.assertEqual([x[0] for x in fake.calls],['imoveis','importacoes_uf'])
        self.assertEqual(fake.calls[1][1][0]['count'],1)
if __name__=='__main__':unittest.main()
