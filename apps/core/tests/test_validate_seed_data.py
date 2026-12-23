import json
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase

DATA_DIR = Path(__file__).resolve().parents[3] / 'data'


class ValidateSeedDataTests(SimpleTestCase):
    def test_canonical_data_passes(self):
        call_command('validate_seed_data', data_dir=DATA_DIR)

    def _run_fixture(self, files, expected_message):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for filename, payload in files.items():
                (root / filename).write_text(json.dumps(payload), encoding='utf-8')
            output = StringIO()
            with self.assertRaises(CommandError):
                call_command('validate_seed_data', data_dir=root, stdout=output, stderr=output)
            self.assertIn(expected_message, output.getvalue())
            return output.getvalue()

    def _base_files(self):
        filenames = (
            'book_character_relationships.json',
            'books.json',
            'cabins.json',
            'characters.json',
            'creatures.json',
            'events.json',
            'factions.json',
            'family_relationships.json',
            'gods.json',
            'image_gallery_overrides.json',
            'images.json',
            'locations.json',
            'monster_defeats.json',
            'monsters.json',
            'powers.json',
            'prophecies.json',
            'quests.json',
            'titans.json',
            'weapons.json',
        )
        files = {filename: [] for filename in filenames}
        files['books.json'] = [
            {
                'expected_slug': 'book-one',
                'series': 'percy_jackson_and_the_olympians',
                'book_number': 1,
            }
        ]
        files['book_character_relationships.json'] = [
            {
                'book_slug': 'book-one',
                'narrators': [],
                'narrator_slugs': [],
                'main_characters': [],
                'antagonists': [],
            }
        ]
        files['images.json'] = {'entities': []}
        files['image_gallery_overrides.json'] = {}
        return files

    def test_required_seed_file_must_exist(self):
        files = self._base_files()
        del files['factions.json']
        self._run_fixture(files, '[ERROR] factions.json ?: required seed file is missing')

    def test_duplicate_expected_slug(self):
        files = self._base_files()
        files['characters.json'] = [{'expected_slug': 'duplicate'}, {'expected_slug': 'duplicate'}]
        self._run_fixture(files, 'characters.json duplicate: duplicate expected_slug')

    def test_book_number_rejects_boolean(self):
        files = self._base_files()
        files['books.json'][0]['book_number'] = True
        self._run_fixture(files, 'books.json book-one: book_number must be an integer or null')

    def test_duplicate_book_series_number(self):
        files = self._base_files()
        files['books.json'].append(
            {
                'expected_slug': 'book-two',
                'series': 'percy_jackson_and_the_olympians',
                'book_number': 1,
            }
        )
        files['book_character_relationships.json'].append(
            {'book_slug': 'book-two', 'narrators': [], 'narrator_slugs': []}
        )
        self._run_fixture(files, 'books.json book-one: duplicate (series, book_number)')

    def test_unresolved_slug_reference(self):
        files = self._base_files()
        files['events.json'] = [{'expected_slug': 'event-one', 'location_slug': 'missing'}]
        self._run_fixture(
            files, "events.json event-one: location_slug references unknown slug 'missing'"
        )

    def test_monster_defeat_god_slugs_must_resolve(self):
        files = self._base_files()
        files['monster_defeats.json'] = [
            {
                'monster_slug': 'monster-one',
                'defeated_by_slug': 'character-one',
                'god_slugs': ['missing-god'],
            }
        ]
        self._run_fixture(
            files,
            "monster_defeats.json 0: god_slugs references unknown slug 'missing-god'",
        )

    def test_creature_book_appearance_slugs_must_resolve(self):
        files = self._base_files()
        files['creatures.json'] = [
            {
                'expected_slug': 'eidolons',
                'first_appearance_book_slug': 'missing-book',
                'books_appeared_in_slugs': ['missing-book'],
            }
        ]
        self._run_fixture(
            files,
            "creatures.json eidolons: books_appeared_in_slugs references unknown slug 'missing-book'",
        )

    def test_invalid_model_choice(self):
        files = self._base_files()
        files['books.json'][0]['series'] = 'invalid'
        self._run_fixture(files, "books.json book-one: series has invalid choice 'invalid'")

    def test_invalid_choice_shape_is_reported(self):
        files = self._base_files()
        files['books.json'][0]['series'] = []
        self._run_fixture(files, 'books.json book-one: series has invalid choice []')

    def test_seed_file_root_must_be_a_list(self):
        files = self._base_files()
        files['books.json'] = {'expected_slug': 'book-one'}
        self._run_fixture(files, '[ERROR] books.json ?: root must be a list')

    def test_seed_records_must_be_objects(self):
        files = self._base_files()
        files['books.json'] = [7]
        self._run_fixture(files, '[ERROR] books.json 0: record must be an object')

    def test_family_relationship_root_must_be_a_list(self):
        files = self._base_files()
        files['family_relationships.json'] = 0
        self._run_fixture(files, '[ERROR] family_relationships.json ?: root must be a list')

    def test_book_relationship_root_must_be_a_list_without_indirect_errors(self):
        files = self._base_files()
        files['book_character_relationships.json'] = 0
        output = self._run_fixture(
            files, '[ERROR] book_character_relationships.json ?: root must be a list'
        )
        self.assertNotIn('book has no relationship record', output)

    def test_invalid_affiliation_choice(self):
        files = self._base_files()
        files['characters.json'] = [{'expected_slug': 'character-one', 'affiliation': ['invalid']}]
        self._run_fixture(
            files, "characters.json character-one: affiliation has invalid choice 'invalid'"
        )

    def test_typed_reference_must_be_a_list(self):
        files = self._base_files()
        files['events.json'] = [{'expected_slug': 'event-one', 'participants': ''}]
        self._run_fixture(files, 'events.json event-one: participants must be a list')

    def test_typed_reference_must_resolve(self):
        files = self._base_files()
        files['book_character_relationships.json'][0]['narrators'] = [
            {'type': 'character', 'slug': 'missing'}
        ]
        self._run_fixture(
            files,
            "book_character_relationships.json book-one: narrators references unknown entity 'character':'missing'",
        )

    def test_book_missing_relationship_record(self):
        files = self._base_files()
        files['book_character_relationships.json'] = []
        self._run_fixture(
            files, 'book_character_relationships.json book-one: book has no relationship record'
        )

    def test_book_relationship_must_name_a_real_book(self):
        files = self._base_files()
        files['book_character_relationships.json'][0]['book_slug'] = 'missing'
        self._run_fixture(
            files,
            "book_character_relationships.json missing: book_slug references unknown slug 'missing'",
        )

    def test_book_must_have_only_one_relationship_record(self):
        files = self._base_files()
        files['book_character_relationships.json'].append(
            {'book_slug': 'book-one', 'narrators': [], 'narrator_slugs': []}
        )
        self._run_fixture(
            files, 'book_character_relationships.json book-one: book has 2 relationship records'
        )

    def test_narrator_compatibility_fields_must_match(self):
        files = self._base_files()
        files['book_character_relationships.json'][0]['narrator_slugs'] = ['missing']
        self._run_fixture(files, 'narrator_slugs does not match Character narrators in order')

    def test_appearance_references_must_have_list_shape(self):
        files = self._base_files()
        files['characters.json'] = [
            {
                'expected_slug': 'character-one',
                'first_appearance_book_slug': 'book-one',
                'books_appeared_in_slugs': 7,
            }
        ]
        self._run_fixture(
            files,
            'characters.json character-one: books_appeared_in_slugs has invalid reference shape',
        )

    def test_first_appearance_must_be_in_appearance_list(self):
        files = self._base_files()
        files['characters.json'] = [
            {
                'expected_slug': 'character-one',
                'first_appearance_book_slug': 'book-one',
                'books_appeared_in_slugs': [],
            }
        ]
        self._run_fixture(files, 'first_appearance_book_slug is not in books_appeared_in_slugs')

    def test_image_override_entity_must_exist(self):
        files = self._base_files()
        files['image_gallery_overrides.json'] = {
            'characters': {'missing': {'primary_file_title': 'File:missing.png'}}
        }
        self._run_fixture(
            files, 'image_gallery_overrides.json missing: unknown image entity characters:missing'
        )

    def test_image_entity_must_resolve(self):
        files = self._base_files()
        files['images.json'] = {
            'entities': [{'entity_type': 'characters', 'entity_slug': 'missing', 'images': []}]
        }
        self._run_fixture(files, 'images.json missing: unknown image entity characters:missing')

    def test_image_choice_must_be_valid(self):
        files = self._base_files()
        files['images.json'] = {
            'entities': [
                {
                    'entity_type': 'characters',
                    'entity_slug': 'character-one',
                    'images': [{'category': 'invalid'}],
                }
            ]
        }
        files['characters.json'] = [{'expected_slug': 'character-one'}]
        self._run_fixture(files, "images[0].category has invalid choice 'invalid'")

    def test_unknown_reference_field_is_an_error(self):
        files = self._base_files()
        files['characters.json'] = [{'expected_slug': 'character-one', 'unmapped_slug': 'missing'}]
        self._run_fixture(files, 'validator does not check reference field unmapped_slug')

    def test_unknown_typed_reference_field_is_an_error(self):
        files = self._base_files()
        files['characters.json'] = [
            {'expected_slug': 'character-one', 'unknown_refs': [{'type': 'character', 'slug': 'x'}]}
        ]
        self._run_fixture(files, 'validator does not check typed reference field unknown_refs')

    def test_unknown_image_entity_type_is_an_error(self):
        files = self._base_files()
        files['images.json'] = {
            'entities': [{'entity_type': 'unknown', 'entity_slug': 'missing', 'images': []}]
        }
        self._run_fixture(files, 'images.json missing: unknown image entity type unknown')

    def test_power_image_entity_must_match_a_seeded_power(self):
        files = self._base_files()
        files['images.json'] = {
            'entities': [{'entity_type': 'powers', 'entity_name': 'missing-power', 'images': []}]
        }
        self._run_fixture(
            files, 'images.json missing-power: unknown image entity powers:missing-power'
        )
