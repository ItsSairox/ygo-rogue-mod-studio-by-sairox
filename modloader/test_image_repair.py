import tempfile,unittest,io,sys
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from PIL import Image
from workspace import Workspace
import image_repair as r
import native as n

def img(path,color='red'):
 path.parent.mkdir(parents=True,exist_ok=True);Image.new('RGB',(177,258),color).save(path)

class RepairTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.game=Path(self.tmp.name);self.ws=Workspace(self.game);self.ws.project=self.game/'project';self.ws.project.mkdir();self.ws.cards={i:{'id':i,'name':name} for i,name in [(37083210,'Cross Counter'),(37742478,'Honest'),(59983499,'Dancing Elf'),(12600382,'Exodia Necross'),(111,'Dependency card')]};self.ws.source={i:'Base game' for i in self.ws.cards};self.ws.source[37742478]='GX';self.ws.source[111]='Dependency';self.ws.dependency_art={};self.ws.art_paths={};self.ws.records=lambda kind:[{'id':37742478}]
 def test_valid_fallback_and_cache(self):
  p=self.ws.project/'cards/art/37083210.jpg';p.parent.mkdir(parents=True);p.write_bytes(b'broken');good=self.game/'assets/cards/37083210.jpg';img(good)
  self.assertEqual(self.ws.card_art(37083210),good);self.assertTrue(self.ws.has_art(37083210));self.assertFalse(self.ws.has_art(37742478))
  nested=self.game/'assets/assets/cards/59983499.jpg';img(nested);self.assertEqual(self.ws.card_art(59983499),nested)
  img(self.game/'assets/cards/111.jpg');self.ws.dependency_art[111]=b'invalid';self.assertTrue(self.ws.has_art(111))
 def test_repair_all_sources(self):
  good=self.game/'assets/cards/37083210.jpg';img(good);original=good.read_bytes();img(self.game/'android/web/assets/cards/59983499.jpg')
  def download(url,dest):
   if 'cards_cropped' in url:raise OSError('simulated 404')
   img(dest)
  with patch.object(n,'get_image',download):report=r.repair(self.ws,list(self.ws.cards))
  self.assertFalse(report['image_errors'],report);self.assertEqual(good.read_bytes(),original)
  self.assertTrue(r.valid_full(self.game/'assets/cards/59983499.jpg'));self.assertTrue(r.valid_full(self.game/'assets/cards/12600382.jpg'));self.assertTrue(r.valid_full(self.ws.project/'cards/art/37742478.jpg'));self.assertTrue(n.valid_image(self.ws.project/'assets/artworks/37742478.jpg'));self.assertTrue(r.valid_full(self.ws.project/'cards/art/111.jpg'))
  self.assertTrue((self.ws.project/'reports/image-repair.json').is_file());self.assertFalse((self.ws.project/'cards/cards.json').exists())
  with patch.object(n,'get_image',side_effect=AssertionError('unexpected network request')):second=r.repair(self.ws,list(self.ws.cards))
  self.assertFalse(second['image_errors']);self.assertEqual(len(second['already_available']),5)
 def test_failed_download(self):
  with patch.object(n,'get_image',side_effect=OSError('404')):report=r.repair(self.ws,[12600382])
  self.assertEqual(len(report['image_errors']),1);self.assertFalse((self.game/'assets/cards/12600382.jpg').exists())

if __name__=='__main__':unittest.main()
