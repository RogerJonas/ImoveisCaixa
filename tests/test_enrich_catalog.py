import sys
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'collector'))
from enrich_catalog import result,valid_image_header,API,Blocked
class NoWait:
    def wait(self):pass
ID='12345678901'
JOB={'id':ID,'url':'https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel='+ID}
PHOTO='https://venda-imoveis.caixa.gov.br/fotos/F12345678901.jpg'
PARSED={'photos':[PHOTO,PHOTO],'details':{'rooms':2.0,'nota':'não publicar'},'documents':{'matricula':'https://venda-imoveis.caixa.gov.br/matricula.pdf'},'finance':True,'fgts':None}
class TestEnrichment(unittest.TestCase):
    def test_mime_magic(self):
        self.assertTrue(valid_image_header('image/jpeg',b'\xff\xd8\xffabc'))
        self.assertFalse(valid_image_header('image/jpeg',b'<html>denied'))
        self.assertTrue(valid_image_header('image/png',b'\x89PNG\r\n\x1a\n'))
        self.assertFalse(valid_image_header('image/webp',b'RIFF0000HTML'))
    def test_dedupe_and_fields(self):
        with patch('enrich_catalog.fetch',return_value=ID),patch('enrich_catalog.parse_detail',return_value=PARSED),patch('enrich_catalog.validate_photo',return_value={'url':PHOTO,'content_type':'image/jpeg','size_bytes':100}) as v:
            r=result(JOB,NoWait())
            self.assertEqual(r['status'],'completed')
            self.assertEqual(len(r['photos']),1)
            self.assertEqual(v.call_count,1)
            self.assertNotIn('nota',r['details'])
    def test_missing_id(self):
        with patch('enrich_catalog.fetch',return_value='outra página'):
            self.assertEqual(result(JOB,NoWait())['status'],'retry')
    def test_image_blocked(self):
        with patch('enrich_catalog.fetch',return_value=ID),patch('enrich_catalog.parse_detail',return_value=PARSED),patch('enrich_catalog.validate_photo',side_effect=Blocked('HTTP 429')):
            self.assertEqual(result(JOB,NoWait())['status'],'blocked')
    def test_page_blocked(self):
        with patch('enrich_catalog.fetch',side_effect=HTTPError(JOB['url'],403,'Forbidden',{},None)):
            self.assertEqual(result(JOB,NoWait())['status'],'blocked')
    def test_no_photos(self):
        with patch('enrich_catalog.fetch',return_value=ID),patch('enrich_catalog.parse_detail',return_value={**PARSED,'photos':[]}):
            self.assertEqual(result(JOB,NoWait())['status'],'no_photos')
    def test_public_key_rejected(self):
        with self.assertRaises(ValueError): API('https://test.supabase.co','sb_publishable_test')
if __name__=='__main__':unittest.main()
