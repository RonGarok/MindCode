import tempfile
import unittest
from pathlib import Path
from seria.knowledge import KnowledgeStore

class AdditiveKnowledgeTests(unittest.TestCase):
    def test_seed_insert_is_idempotent_and_does_not_replace_existing_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=KnowledgeStore(str(Path(tmp)/"knowledge.sqlite"))
            uri="seria://corpus/fr/test"
            original="Contenu initial suffisamment long pour être conservé dans la base documentaire. "*4
            replacement="Contenu différent qui ne doit pas remplacer la fiche déjà enregistrée. "*4
            self.assertTrue(store.add_document_if_absent(uri,"Titre initial",original,0.75))
            self.assertFalse(store.add_document_if_absent(uri,"Titre modifié",replacement,0.75))
            results=store.search("initial conservé",limit=3)
            self.assertTrue(any(row["url"]==uri and "initial" in row["content"] for row in results))
            self.assertEqual(store.count(),1)

if __name__=="__main__": unittest.main()
