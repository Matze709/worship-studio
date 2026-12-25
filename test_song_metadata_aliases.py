"""SNG header aliases in the editor and export, without dropping custom data."""
import unittest
from importer import song,song_metadata_value,update_song_metadata,section_key
from editing_tools import validate_song
from churchtools_writeback import sng_bytes
from song_settings import song_credits

class SongMetadataTests(unittest.TestCase):
    def test_sng_copyright_and_extra_headers_preserved(self):
        original=song(b'#Title=Example\n#Author=Author\n#CCLI=123\n#(c)=Example rights\n#LangCount=1\n#ChurchSongID=42\n#Categories=Example category\n#Editor=SongBeamer\n#Version=3\n#VerseOrder=Vers 1\n---\nVers 1\nBeispieltext\n')
        metadata=original['metadata']
        self.assertEqual(song_metadata_value(metadata,'Copyright'),'Example rights')
        self.assertEqual(song_metadata_value(metadata,'Categories'),'Example category')
        self.assertIn('Example rights',song_credits({'song':original}))
        self.assertEqual(update_song_metadata(metadata,{'Copyright':'Example rights','Composer':'','Publisher':''}),metadata)
        edited=update_song_metadata(metadata,{'Copyright':'New rights','Categories':'New category'})
        result=validate_song(original,edited,original['sections'],original['order'],section_key)
        exported=song(sng_bytes(result))
        self.assertEqual(exported['metadata'],{**metadata,'(c)':'New rights','Categories':'New category'})
        self.assertNotIn('Copyright',exported['metadata'])
        self.assertEqual(exported['sections'],original['sections'])
    def test_alias_case_and_empty_legacy_field(self):
        meta={'Copyright':'','(c)':'Rights','CCLI-Lizenz':'123','Music':'Composer'}
        self.assertEqual(song_metadata_value(meta,'Copyright'),'Rights')
        self.assertEqual(song_metadata_value(meta,'CCLI'),'123')
        self.assertEqual(song_metadata_value(meta,'Composer'),'Composer')
        self.assertEqual(update_song_metadata(meta,{'Copyright':''}),{**meta,'(c)':''})
