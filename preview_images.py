"""Bounded image previews, decoded off the Tk thread with latest-request delivery."""
from collections import OrderedDict, deque
from pathlib import Path
from queue import Empty, Queue
import threading

from PIL import Image, ImageOps


class PreviewCache:
    def __init__(self, budget=48*1024*1024, limit=256):
        self.budget, self.limit = budget, limit
        self.entries = OrderedDict()
        self.bytes = 0
        self.lock = threading.Lock()

    def load(self, path, size, cover=False):
        path = Path(path).absolute()
        stat = path.stat()
        key = (path, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size, size, cover)
        with self.lock:
            if key in self.entries:
                self.entries.move_to_end(key)
                return self.entries[key]
        with Image.open(path) as source:
            # JPEG can decode at reduced resolution. Other formats still
            # decode off the UI thread, not once per Tk canvas.
            if not cover:
                width,height=source.size
                limits=size[::-1] if source.getexif().get(274,1) in (5,6,7,8) else size
                factor=min(1,limits[0]/width,limits[1]/height)
                source.draft('RGB',(max(1,int(width*factor)),max(1,int(height*factor))))
            image = ImageOps.exif_transpose(source).convert('RGB')
            if cover:
                image = ImageOps.fit(image, size, Image.Resampling.LANCZOS)
            else:
                image.thumbnail(size, Image.Resampling.LANCZOS, reducing_gap=2.0)
        cost = image.width * image.height * 3
        with self.lock:
            if key in self.entries:
                return self.entries[key]
            for old in list(self.entries):
                if old[0] == path and old[1:4] != key[1:4]:
                    evicted = self.entries.pop(old)
                    self.bytes -= evicted.width * evicted.height * 3
            if cost <= self.budget:
                self.entries[key] = image
                self.bytes += cost
                while self.bytes > self.budget or len(self.entries) > self.limit:
                    _, evicted = self.entries.popitem(last=False)
                    self.bytes -= evicted.width * evicted.height * 3
        return image


class PreviewImages:
    """One worker for the selected preview, one for tiles; Tk callbacks stay on Tk."""
    def __init__(self, root, cache=None):
        self.root = root
        self.cache = cache or PreviewCache()
        self.condition = threading.Condition()
        self.jobs = {'preview': deque(), 'tiles': deque()}
        self.pending = {}
        self.results = Queue()
        self.serial = 0
        self.poll_job = None
        self.closed = False
        for group in self.jobs:
            threading.Thread(target=self.worker, args=(group,), daemon=True,
                             name='worship-images-'+group).start()

    def request(self, group, slot, path, size, callback, cover=False):
        if self.closed:return
        key = (group, slot)
        self.serial += 1
        token = self.serial
        with self.condition:
            self.pending[key] = (token, callback)
            self.jobs[group].append((key, token, path, tuple(size), cover))
            self.condition.notify_all()
        if self.poll_job is None:self.poll_job = self.root.after(16, self.poll)

    def discard(self, group, slot):
        with self.condition:self.pending.pop((group,slot),None)

    def cancel(self, group):
        with self.condition:
            for key in list(self.pending):
                if key[0] == group:self.pending.pop(key)
            self.jobs[group].clear()

    def worker(self, group):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.closed or self.jobs[group])
                if self.closed:return
                key, token, path, size, cover = self.jobs[group].popleft()
                if self.pending.get(key, (None,))[0] != token:continue
            try:image, error = self.cache.load(path, size, cover), None
            except Exception as exc:image, error = None, str(exc)
            with self.condition:
                if not self.closed and self.pending.get(key, (None,))[0] == token:
                    self.results.put((key, token, image, error))

    def poll(self):
        self.poll_job = None
        # A long deck must not monopolize Tk even if many thumbnails are ready.
        delivered=0
        while delivered<8:
            try:key, token, image, error = self.results.get_nowait()
            except Empty:break
            with self.condition:
                entry = self.pending.get(key)
                if entry is None or entry[0] != token:continue
                _, callback = self.pending.pop(key)
            delivered+=1
            try:callback(image, error)
            except Exception:
                import sys
                self.root.report_callback_exception(*sys.exc_info())
        if not self.closed and (self.pending or not self.results.empty()):
            self.poll_job = self.root.after(16, self.poll)

    def close(self):
        with self.condition:
            self.closed = True
            self.pending.clear()
            for jobs in self.jobs.values():jobs.clear()
            self.condition.notify_all()
        if self.poll_job is not None:
            self.root.after_cancel(self.poll_job);self.poll_job = None
