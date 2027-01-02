import json
import tempfile
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from apps.bestiary.models import Creature, CreatureMember


class SeedCreaturesCommandTests(TestCase):
    def test_seed_resolves_typed_members_and_is_idempotent(self):
        for command in ('seed_books', 'seed_gods', 'seed_titans'):
            call_command(command, stdout=StringIO())
        character_output = StringIO()
        monster_output = StringIO()
        call_command('seed_characters', stdout=character_output)
        call_command('seed_monsters', stdout=monster_output)

        output = StringIO()
        call_command('seed_creatures', stdout=output)

        self.assertEqual(Creature.objects.count(), 35)
        self.assertEqual(Creature.objects.filter(wiki_url__isnull=False).count(), 35)
        hyperboreans = Creature.objects.get(slug='hyperborean-giants')
        self.assertEqual(hyperboreans.first_appearance_book.slug, 'the-last-olympian')
        self.assertEqual(
            Creature.objects.get(slug='pegasus').wiki_url,
            'https://riordan.fandom.com/wiki/Pegasus_%28species%29',
        )
        myrmekes = Creature.objects.get(slug='myrmekes')
        self.assertEqual(myrmekes.alignment, 'independent')
        self.assertEqual(
            myrmekes.origin,
            'Ancient Greek myth, originating on the island of Aegina before being transformed by Zeus into the Myrmidons.',
        )
        self.assertEqual(
            myrmekes.abilities,
            ['acid spitting', 'poisonous bite', 'armored exoskeleton', 'swarm tactics'],
        )
        self.assertEqual(myrmekes.notable_members.count(), 0)
        self.assertEqual(myrmekes.wiki_url, 'https://riordan.fandom.com/wiki/Myrmekes')
        self.assertEqual(CreatureMember.objects.count(), 20)
        self.assertNotIn('[WARN]', character_output.getvalue())
        self.assertNotIn('[WARN]', monster_output.getvalue())
        self.assertNotIn('[WARN]', output.getvalue())

        satyr = Creature.objects.get(slug='satyr')
        self.assertEqual(satyr.alignment, 'olympian')
        self.assertEqual(satyr.notable_members.count(), 5)
        self.assertIn('gleeson-hedge', satyr.notable_members.values_list('slug', flat=True))

        cyclops = Creature.objects.get(slug='cyclops')
        self.assertEqual(list(cyclops.notable_members.values_list('slug', flat=True)), ['tyson'])
        self.assertEqual(
            cyclops.member_records.get(member_monster__slug='polyphemus').member_monster.name,
            'Polyphemus',
        )

        fury = Creature.objects.get(slug='fury')
        self.assertEqual(
            fury.member_records.get(member_monster__slug='alecto').member_monster.name,
            'Alecto',
        )
        pegasus = Creature.objects.get(slug='pegasus')
        self.assertEqual(pegasus.notable_members.count(), 3)

        expected_books = {
            'storm-spirits': [
                'the-lost-hero',
                'the-mark-of-athena',
                'the-house-of-hades',
                'the-blood-of-olympus',
            ],
            'earthborn': [
                'percy-jacksons-greek-heroes',
                'the-lost-hero',
                'the-son-of-neptune',
                'the-house-of-hades',
                'the-blood-of-olympus',
            ],
            'lycanthropes': ['the-lost-hero', 'the-blood-of-olympus'],
        }
        for slug, book_slugs in expected_books.items():
            with self.subTest(creature=slug):
                creature = Creature.objects.get(slug=slug)
                self.assertEqual(creature.first_appearance_book.slug, 'the-lost-hero')
                self.assertEqual(
                    list(creature.books_appeared_in.values_list('slug', flat=True)),
                    book_slugs,
                )
                self.assertEqual(creature.alignment, 'neutral')

        eidolons = Creature.objects.get(slug='eidolons')
        self.assertEqual(eidolons.first_appearance_book.slug, 'the-mark-of-athena')
        self.assertSetEqual(
            set(eidolons.books_appeared_in.values_list('slug', flat=True)),
            {'the-mark-of-athena', 'the-house-of-hades'},
        )
        expected_appearances = {
            'cretan-bull': ('percy-jacksons-greek-heroes', ['percy-jacksons-greek-heroes']),
            'leucrotae': ('the-diary-of-luke-castellan', ['the-diary-of-luke-castellan']),
            'maenads': (
                'leo-valdez-and-the-quest-for-buford',
                [
                    'percy-jacksons-greek-gods',
                    'percy-jacksons-greek-heroes',
                    'leo-valdez-and-the-quest-for-buford',
                ],
            ),
        }
        for slug, (first_appearance, book_slugs) in expected_appearances.items():
            with self.subTest(creature=slug):
                creature = Creature.objects.get(slug=slug)
                self.assertEqual(creature.first_appearance_book.slug, first_appearance)
                self.assertEqual(
                    list(creature.books_appeared_in.values_list('slug', flat=True)), book_slugs
                )

        rerun = StringIO()
        call_command('seed_creatures', stdout=rerun)
        self.assertEqual(Creature.objects.count(), 35)
        self.assertEqual(CreatureMember.objects.count(), 20)
        self.assertEqual(satyr.notable_members.count(), 5)
        self.assertIn('35 updated', rerun.getvalue())

    def test_unknown_book_warns_and_keeps_creature(self):
        entries = [
            {
                'name': 'Test Creature',
                'expected_slug': 'test-creature',
                'first_appearance_book_slug': 'missing-book',
                'books_appeared_in_slugs': ['missing-book'],
            }
        ]
        with tempfile.TemporaryDirectory() as directory:
            data_file = Path(directory) / 'creatures.json'
            data_file.write_text(json.dumps(entries), encoding='utf-8')
            with patch('apps.bestiary.management.commands.seed_creatures.DATA_FILE', data_file):
                output = StringIO()
                call_command('seed_creatures', stdout=output)

        creature = Creature.objects.get(slug='test-creature')
        self.assertIsNone(creature.first_appearance_book)
        self.assertEqual(creature.books_appeared_in.count(), 0)
        self.assertIn("[WARN] Unresolved first appearance book 'missing-book'", output.getvalue())
        self.assertIn("[WARN] Unresolved book appearance 'missing-book'", output.getvalue())
