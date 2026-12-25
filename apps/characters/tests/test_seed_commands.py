import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from apps.characters.models import Character
from apps.divinities.family import serialize_family
from tests.makers import make_book, make_character


class SeedCharactersCommandTests(TestCase):
    def test_seed_v3_records_and_titan_parent(self):
        for command in (
            'seed_books',
            'seed_gods',
            'seed_titans',
            'seed_characters',
            'seed_items',
            'seed_monsters',
            'seed_creatures',
            'seed_divine_relationships',
        ):
            call_command(command, stdout=StringIO())

        output = StringIO()
        call_command('seed_characters', stdout=output)

        phaethon = Character.objects.get(slug='phaethon')
        family = serialize_family(phaethon)
        self.assertEqual(family['parents'][0]['slug'], 'helios')
        self.assertEqual(family['parents'][0]['type'], 'titan')
        self.assertEqual(
            phaethon.special_states,
            ["Struck down by Zeus's lightning bolt to stop the sun chariot from burning the Earth"],
        )
        self.assertEqual(Character.objects.count(), 146)
        self.assertEqual(Character.objects.filter(wiki_url__isnull=False).count(), 132)
        leila = Character.objects.get(slug='leila')
        self.assertEqual(leila.first_appearance_book.slug, 'the-house-of-hades')
        midas = Character.objects.get(slug='midas')
        self.assertEqual(midas.character_type, 'demigod')
        self.assertEqual(midas.species, 'demigod')
        self.assertTrue(midas.is_demigod)
        self.assertEqual(Character.objects.get(slug='phoebe-hunter').name, 'Phoebe')
        self.assertEqual(Character.objects.get(slug='phoebe-hunter').status, 'deceased')
        jacob = Character.objects.get(slug='jacob')
        self.assertEqual(jacob.first_appearance_book.slug, 'the-son-of-neptune')
        self.assertEqual(jacob.books_appeared_in.count(), 2)
        michael_varus = Character.objects.get(slug='michael-varus')
        self.assertEqual(
            michael_varus.description,
            "A former Camp Jupiter praetor from the Fifth Cohort and son of Janus, who died in the 1980s after losing the legion's eagle in Alaska. Gaea brings his ghost to Odysseus' Palace, where he stabs Jason with an Imperial Gold gladius before Piper cuts him down.",
        )
        seymour = Character.objects.get(slug='seymour')
        self.assertEqual(seymour.character_type, 'creature')
        self.assertFalse(seymour.is_demigod)
        self.assertIn(
            'the-mark-of-athena', seymour.books_appeared_in.values_list('slug', flat=True)
        )
        self.assertEqual(
            Character.objects.get(slug='mrs-oleary').wiki_url,
            "https://riordan.fandom.com/wiki/Mrs._O'Leary",
        )
        acrisius = Character.objects.get(slug='king-acrisius')
        self.assertEqual(acrisius.species, 'human')
        self.assertEqual(acrisius.first_appearance_book.slug, 'percy-jacksons-greek-heroes')
        self.assertFalse(acrisius.is_demigod)
        self.assertEqual(acrisius.wiki_url, 'https://riordan.fandom.com/wiki/Acrisius')
        polydectes = Character.objects.get(slug='king-polydectes')
        self.assertEqual(polydectes.status, 'deceased')
        self.assertEqual(polydectes.wiki_url, 'https://riordan.fandom.com/wiki/Polydectes')
        self.assertEqual(polydectes.first_appearance_book.slug, 'percy-jacksons-greek-heroes')
        odysseus = Character.objects.get(slug='odysseus')
        self.assertFalse(odysseus.is_demigod)
        self.assertIsNone(odysseus.divine_parent)
        for slug in ('daedalus', 'eurytion', 'king-minos', 'perseus'):
            self.assertIsNone(Character.objects.get(slug=slug).cabin_number)
        self.assertNotIn('[WARN]', output.getvalue())

        rerun_output = StringIO()
        call_command('seed_characters', stdout=rerun_output)
        self.assertEqual(Character.objects.count(), 146)
        self.assertIn(
            'Characters seeded: 0 created, 146 updated, 0 errors.', rerun_output.getvalue()
        )

    def test_missing_wiki_url_does_not_clear_existing_value(self):
        character = make_character(
            name='Percy Jackson', wiki_url='https://riordan.fandom.com/wiki/Existing_Percy'
        )
        data = [{'name': 'Percy Jackson', 'expected_slug': 'percy-jackson'}]

        with TemporaryDirectory() as temp_dir:
            data_file = Path(temp_dir) / 'characters.json'
            data_file.write_text(json.dumps(data), encoding='utf-8')
            with patch('apps.characters.management.commands.seed_characters.DATA_FILE', data_file):
                call_command('seed_characters', stdout=StringIO())

        character.refresh_from_db()
        self.assertEqual(character.wiki_url, 'https://riordan.fandom.com/wiki/Existing_Percy')

    def test_unresolved_foreign_keys_are_null_and_slug_lists_omit_missing_refs(self):
        valid_book = make_book(title='Valid Book')
        data = [
            {
                'name': 'Unresolved References Character',
                'expected_slug': 'unresolved-references-character',
                'character_type': 'mortal',
                'species': 'human',
                'divine_parent_slug': 'missing-divine-parent',
                'mortal_parent_ref_slug': 'missing-mortal-parent',
                'empathy_link_slug': 'missing-empathy-link',
                'first_appearance_book_slug': 'missing-first-book',
                'sibling_slugs': ['missing-sibling'],
                'books_appeared_in_slugs': [valid_book.slug, 'missing-appeared-book'],
            }
        ]

        with TemporaryDirectory() as temp_dir:
            data_file = Path(temp_dir) / 'characters.json'
            data_file.write_text(json.dumps(data), encoding='utf-8')
            output = StringIO()
            with patch('apps.characters.management.commands.seed_characters.DATA_FILE', data_file):
                call_command('seed_characters', stdout=output)

        character = Character.objects.get(slug='unresolved-references-character')
        self.assertIsNone(character.divine_parent)
        self.assertIsNone(character.divine_parent_titan)
        self.assertIsNone(character.mortal_parent_ref)
        self.assertIsNone(character.empathy_link)
        self.assertIsNone(character.first_appearance_book)
        self.assertEqual(list(character.siblings.all()), [])
        self.assertEqual(list(character.books_appeared_in.all()), [valid_book])
        self.assertEqual(output.getvalue().count('[WARN]'), 6)
        self.assertIn(
            "[WARN] Unresolved divine parent 'missing-divine-parent'",
            output.getvalue(),
        )
