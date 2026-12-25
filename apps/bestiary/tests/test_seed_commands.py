import json
import tempfile
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from apps.bestiary.models import Monster, MonsterDefeat
from apps.divinities.models import God


class MonsterSeedCommandTests(TestCase):
    def test_seed_gods_on_defeats_is_idempotent_and_warns_for_unknown_gods(self):
        for command in ('seed_books', 'seed_gods', 'seed_titans', 'seed_characters'):
            call_command(command, stdout=StringIO())
        call_command('seed_monsters', stdout=StringIO())
        entries = [
            {
                'monster_slug': 'medusa',
                'defeated_by_slug': 'percy-jackson',
                'method': 'Zeus-assisted defeat',
                'god_slugs': ['zeus'],
            },
            {
                'monster_slug': 'medusa',
                'defeated_by_slug': 'percy-jackson',
                'method': 'Unknown god defeat',
                'god_slugs': ['unknown-god'],
            },
        ]

        with tempfile.TemporaryDirectory() as directory:
            data_file = Path(directory) / 'monster_defeats.json'
            data_file.write_text(json.dumps(entries), encoding='utf-8')
            with patch(
                'apps.bestiary.management.commands.seed_monster_defeats.DATA_FILE', data_file
            ):
                output = StringIO()
                call_command('seed_monster_defeats', stdout=output)
                self.assertEqual(MonsterDefeat.objects.count(), 2)
                defeat = MonsterDefeat.objects.get(method='Zeus-assisted defeat')
                zeus = defeat.gods.get()
                self.assertEqual(zeus.slug, 'zeus')
                monster = Monster.objects.get(slug='medusa')
                self.assertIn(zeus, monster.defeated_by_gods.all())
                self.assertIn("Unresolved god 'unknown-god'", output.getvalue())
                self.assertTrue(MonsterDefeat.objects.filter(method='Unknown god defeat').exists())

                rerun = StringIO()
                call_command('seed_monster_defeats', stdout=rerun)
                self.assertEqual(MonsterDefeat.objects.count(), 2)
                self.assertIn('2 existing', rerun.getvalue())

    def test_seed_resolves_relations_and_is_idempotent(self):
        for command in (
            'seed_books',
            'seed_gods',
            'seed_titans',
            'seed_characters',
        ):
            call_command(command, stdout=StringIO())

        output = StringIO()
        call_command('seed_monsters', stdout=output)

        self.assertEqual(Monster.objects.count(), 52)
        self.assertEqual(Monster.objects.filter(wiki_url__isnull=False).count(), 51)
        self.assertIsNone(Monster.objects.get(slug='ma-gasket').parent_entity)
        self.assertEqual(Monster.objects.get(slug='sump').parent_entity, 'Ma Gasket')
        self.assertEqual(Monster.objects.get(slug='torque').parent_entity, 'Ma Gasket')
        self.assertEqual(Monster.objects.get(slug='minotaur').name, 'The Minotaur')
        self.assertEqual(
            Monster.objects.get(slug='alecto').wiki_url,
            'https://riordan.fandom.com/wiki/Alecto',
        )
        antaeus = Monster.objects.get(slug='antaeus')
        self.assertEqual(antaeus.monster_type, 'giant')
        self.assertEqual(antaeus.wiki_url, 'https://riordan.fandom.com/wiki/Antaeus')
        self.assertEqual(antaeus.first_appearance_book.slug, 'the-battle-of-the-labyrinth')
        self.assertEqual(MonsterDefeat.objects.count(), 0)
        self.assertEqual(
            Monster.objects.get(slug='polyphemus').defeated_by.count(),
            0,
        )
        self.assertIn(
            'percy-jacksons-greek-heroes',
            Monster.objects.get(slug='medusa').books_appeared_in.values_list('slug', flat=True),
        )

        defeat_output = StringIO()
        call_command('seed_monster_defeats', stdout=defeat_output)
        self.assertEqual(MonsterDefeat.objects.count(), 49)
        self.assertNotIn("Unresolved Character 'odysseus'", defeat_output.getvalue())
        self.assertTrue(
            MonsterDefeat.objects.filter(
                monster__slug='polyphemus',
                defeated_by__slug='odysseus',
                is_myth=True,
            ).exists()
        )
        self.assertTrue(
            MonsterDefeat.objects.filter(
                monster__slug='polyphemus',
                defeated_by__slug='percy-jackson',
                book__slug='the-sea-of-monsters',
                is_myth=False,
            ).exists()
        )
        lost_hero_enceladus = MonsterDefeat.objects.get(
            monster__slug='enceladus',
            defeated_by__slug='jason-grace',
            book__slug='the-lost-hero',
        )
        self.assertEqual(list(lost_hero_enceladus.gods.values_list('slug', flat=True)), ['zeus'])
        self.assertIn(
            God.objects.get(slug='zeus'), lost_hero_enceladus.monster.defeated_by_gods.all()
        )
        polybotes = Monster.objects.get(slug='polybotes')
        polybotes_defeat = MonsterDefeat.objects.get(
            monster=polybotes, defeated_by__slug='percy-jackson', book__slug='the-son-of-neptune'
        )
        self.assertEqual(list(polybotes_defeat.gods.values_list('slug', flat=True)), ['terminus'])
        self.assertIn(God.objects.get(slug='terminus'), polybotes.defeated_by_gods.all())
        self.assertTrue(
            MonsterDefeat.objects.filter(
                monster__slug='alcyoneus',
                defeated_by__slug='hazel-levesque',
                book__slug='the-son-of-neptune',
            ).exists()
        )
        self.assertNotIn(
            'the-blood-of-olympus',
            Monster.objects.get(slug='alcyoneus').books_appeared_in.values_list('slug', flat=True),
        )
        self.assertTrue(
            MonsterDefeat.objects.filter(
                monster__slug='ma-gasket',
                defeated_by__slug='tyson',
                book__slug='the-son-of-neptune',
            ).exists()
        )
        for monster_slug, character_slug in (
            ('otis', 'jason-grace'),
            ('ephialtes', 'percy-jackson'),
        ):
            defeat = MonsterDefeat.objects.get(
                monster__slug=monster_slug,
                defeated_by__slug=character_slug,
                book__slug='the-mark-of-athena',
            )
            self.assertEqual(list(defeat.gods.values_list('slug', flat=True)), ['dionysus'])
            self.assertIn(God.objects.get(slug='dionysus'), defeat.monster.defeated_by_gods.all())

        cerberus_heracles = MonsterDefeat.objects.get(
            monster__slug='cerberus', defeated_by__slug='heracles'
        )
        self.assertIsNone(cerberus_heracles.book)
        self.assertTrue(cerberus_heracles.is_myth)

        kekrops = Monster.objects.get(slug='kekrops')
        self.assertEqual(kekrops.allegiance, 'gaea_army')
        self.assertEqual(kekrops.parent_entity, 'Gaea')
        porphyrion_defeat = MonsterDefeat.objects.get(
            monster__slug='porphyrion',
            defeated_by__slug='jason-grace',
            book__slug='the-blood-of-olympus',
        )
        self.assertEqual(list(porphyrion_defeat.gods.values_list('slug', flat=True)), ['zeus'])
        polybotes_bo_defeat = MonsterDefeat.objects.get(
            monster__slug='polybotes',
            defeated_by__slug='jason-grace',
            book__slug='the-blood-of-olympus',
        )
        self.assertEqual(
            list(polybotes_bo_defeat.gods.values_list('slug', flat=True)), ['kymopoleia']
        )
        orion_defeat = MonsterDefeat.objects.get(
            monster__slug='orion',
            defeated_by__slug='reyna-avila-ramirez-arellano',
            book__slug='the-blood-of-olympus',
        )
        self.assertEqual(
            set(orion_defeat.gods.values_list('slug', flat=True)), {'athena', 'bellona'}
        )
        self.assertEqual(
            orion_defeat.method,
            "Reyna strangles him with her cloak, which carries Athena's power, while Bellona gives her strength.",
        )
        self.assertEqual(
            Monster.objects.get(slug='hippolytos').description,
            "The Giant born to oppose Hermes; in Piper's vision of the Giants gathered at the Parthenon, he brings Porphyrion news of the demigods' voyage.",
        )
        self.assertFalse(
            MonsterDefeat.objects.filter(
                monster__slug='alcyoneus', book__slug='the-blood-of-olympus'
            ).exists()
        )

        clytius_defeat = MonsterDefeat.objects.get(
            monster__slug='clytius',
            defeated_by__slug='hazel-levesque',
            book__slug='the-house-of-hades',
        )
        self.assertEqual(list(clytius_defeat.gods.values_list('slug', flat=True)), ['hecate'])
        self.assertIn(God.objects.get(slug='hecate'), clytius_defeat.monster.defeated_by_gods.all())
        self.assertFalse(
            MonsterDefeat.objects.filter(
                monster__slug='kelli',
                defeated_by__slug='percy-jackson',
                book__slug='the-house-of-hades',
            ).exists()
        )
        self.assertFalse(
            MonsterDefeat.objects.filter(
                monster__slug='skolopendra',
                defeated_by__slug='leo-valdez',
                book__slug='the-mark-of-athena',
            ).exists()
        )

        defeat_rerun = StringIO()
        call_command('seed_monster_defeats', stdout=defeat_rerun)
        self.assertEqual(MonsterDefeat.objects.count(), 49)
        self.assertIn('49 existing', defeat_rerun.getvalue())

        rerun = StringIO()
        call_command('seed_monsters', stdout=rerun)
        self.assertEqual(Monster.objects.count(), 52)
        self.assertIn('52 updated', rerun.getvalue())
