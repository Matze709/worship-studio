import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image
from preview_images import PreviewCache, PreviewImages


class PreviewImagesTests(unittest.TestCase):
    def test_cache_scales_reuses_invalidates_and_stays_bounded(self):
        cache=PreviewCache(budget=50_000,limit=2)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'large.jpg'
            Image.new('RGB',(1600,900),'red').save(path)
            a=cache.load(path,(160,90))
            self.assertLessEqual(a.width,160)
            self.assertEqual(a.height,90)
            self.assertAlmostEqual(a.width/a.height,160/90,delta=.02)
            with patch('PIL.Image.open',side_effect=AssertionError('unexpected decode')):
                self.assertIs(cache.load(path,(160,90)),a)
            old=path.stat().st_mtime_ns
            Image.new('RGB',(1600,900),'blue').save(path)
            os.utime(path,ns=(old+2_000_000_000,old+2_000_000_000))
            b=cache.load(path,(160,90))
            self.assertIsNot(a,b)
            self.assertGreater(b.getpixel((0,0))[2],240)
            self.assertEqual(len(cache.entries),1)
            c=cache.load(path,(90,90),cover=True)
            self.assertEqual(c.size,(90,90))
            self.assertLessEqual(cache.bytes,50_000)
            self.assertLessEqual(len(cache.entries),2)

    def test_exif_rotated_portrait_retains_orientation(self):
        cache=PreviewCache()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'rotated.jpg'
            image=Image.new('RGB',(800,400),'red')
            exif=image.getexif();exif[274]=6
            image.save(path,exif=exif)
            thumb=cache.load(path,(100,100))
            self.assertEqual(thumb.size,(50,100))

    def test_slow_tile_does_not_block_preview_and_callbacks_are_on_caller_thread(self):
        release=threading.Event(); started=threading.Event(); preview_done=threading.Event()
        current=threading.get_ident()
        def load(path,size,cover):
            self.assertNotEqual(threading.get_ident(),current)
            if path=='slow':
                started.set();release.wait(3)
            else:preview_done.set()
            return path
        root=Mock();cache=Mock();cache.load.side_effect=load
        service=PreviewImages(root,cache)
        result=[]
        try:
            service.request('tiles',1,'slow',(20,20),lambda image,error:result.append(('tile',image)))
            self.assertTrue(started.wait(1))
            service.request('preview',1,'selected',(100,100),lambda image,error:result.append((threading.get_ident(),image)))
            self.assertTrue(preview_done.wait(1))
            until=time.monotonic()+1
            while not result and time.monotonic()<until:
                service.poll();time.sleep(.005)
            self.assertEqual(result,[(current,'selected')])
        finally:
            release.set();service.close()

    def test_cancelled_and_replaced_requests_never_paint_old_selection(self):
        old_started=threading.Event();release=threading.Event()
        def load(path,size,cover):
            if path=='old':
                old_started.set();release.wait(3)
            return path
        root=Mock();cache=Mock();cache.load.side_effect=load
        service=PreviewImages(root,cache)
        results=[]
        try:
            service.request('preview','surface','old',(100,100),lambda image,error:results.append(image))
            self.assertTrue(old_started.wait(1))
            service.cancel('preview')
            service.request('preview','surface','new',(100,100),lambda image,error:results.append(image))
            release.set()
            until=time.monotonic()+1
            while not results and time.monotonic()<until:
                service.poll();time.sleep(.005)
            self.assertEqual(results,['new'])
        finally:
            release.set();service.close()

    def test_failed_image_is_reported_without_discarding_next_result(self):
        root=Mock();cache=Mock();cache.load.side_effect=[OSError('missing'),'ok']
        service=PreviewImages(root,cache);results=[]
        try:
            for n in range(2):
                service.request('tiles',n,str(n),(20,20),lambda image,error:results.append((image,error)))
            until=time.monotonic()+1
            while len(results)<2 and time.monotonic()<until:
                service.poll();time.sleep(.005)
            self.assertEqual(results,[(None,'missing'),('ok',None)])
        finally:service.close()
