import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command
from django.db.models import Q
from django.test import TestCase

from apps.bestiary.models import Creature, Monster
from apps.characters.models import Character
from apps.divinities.family import serialize_family
from apps.divinities.models import DivineRelationship, God, Titan
from apps.divinities.serializers import TitanDetailSerializer
from apps.items.models import Weapon
from apps.narrative.models import Book, Prophecy
from tests.makers import make_book, make_god, make_titan


class DivinitySeedCommandTests(TestCase):
    def test_seed_commands_populate_records_and_are_idempotent(self):
        outputs = []
        for command in (
            'seed_books',
            'seed_gods',
            'seed_titans',
            'seed_characters',
            'seed_items',
            'seed_monsters',
            'seed_creatures',
            'seed_divine_relationships',
            'seed_book_relationships',
            'seed_prophecies',
        ):
            output = StringIO()
            call_command(command, stdout=output)
            outputs.append(output.getvalue())

        self.assertEqual(Book.objects.count(), 22)
        self.assertEqual(God.objects.count(), 59)
        self.assertEqual(God.objects.filter(wiki_url__isnull=False).count(), 58)
        self.assertEqual(
            God.objects.get(slug='tartarus').wiki_url,
            'https://riordan.fandom.com/wiki/Tartarus_(primordial)',
        )
        self.assertEqual(Titan.objects.count(), 23)
        self.assertEqual(Titan.objects.filter(wiki_url__isnull=False).count(), 21)
        self.assertEqual(Titan.objects.get(slug='atlas').display_order, 130)
        self.assertEqual(Titan.objects.get(slug='helios').display_order, 140)
        self.assertEqual(Titan.objects.get(slug='atlas').generation, 'elder_titan')
        self.assertEqual(Weapon.objects.count(), 72)
        spear = Weapon.objects.get(slug='iapetus-spear')
        self.assertEqual(spear.first_appearance_book.slug, 'percy-jackson-and-the-sword-of-hades')
        self.assertEqual(spear.owner_primary_titan.slug, 'iapetus')
        self.assertEqual(
            Titan.objects.get(slug='kronos').wiki_url,
            'https://riordan.fandom.com/wiki/Kronos',
        )
        self.assertEqual(DivineRelationship.objects.count(), 469)
        self.assertEqual(Character.objects.count(), 146)
        for relationship in (
            {'from_god__slug': 'nyx', 'to_god__slug': 'geras'},
            {'from_god__slug': 'nyx', 'to_god__slug': 'eris'},
            {'from_god__slug': 'nyx', 'to_creature__slug': 'arai'},
            {'from_god__slug': 'demeter', 'to_character__slug': 'leila'},
            {'from_god__slug': 'aphrodite', 'to_character__slug': 'michael-kahale'},
            {'from_god__slug': 'hecate', 'to_character__slug': 'lou-ellen-blackstone'},
            {'from_god__slug': 'hermes', 'to_character__slug': 'cecil-markowitz'},
            {'from_god__slug': 'janus', 'to_character__slug': 'michael-varus'},
            {'from_god__slug': 'gaea', 'to_monster__slug': 'kekrops'},
            {'from_god__slug': 'gaea', 'to_monster__slug': 'hippolytos'},
            {'from_god__slug': 'tartarus', 'to_monster__slug': 'hippolytos'},
        ):
            self.assertTrue(
                DivineRelationship.objects.filter(
                    relationship_type='parent_of', **relationship
                ).exists(),
                relationship,
            )
        for relationship_type, relationship in (
            ('parent_of', {'from_titan__slug': 'kronos', 'to_character__slug': 'aphros'}),
            ('parent_of', {'from_character__slug': 'philyra', 'to_character__slug': 'aphros'}),
            ('sibling_of', {'from_character__slug': 'chiron', 'to_character__slug': 'aphros'}),
        ):
            self.assertTrue(
                DivineRelationship.objects.filter(
                    relationship_type=relationship_type,
                    **relationship,
                ).exists()
            )
        self.assertTrue(
            DivineRelationship.objects.filter(
                from_god__slug='tiberinus',
                to_god__slug='rhea-silvia',
                relationship_type='consort_of',
            ).exists()
        )
        tristan = Character.objects.get(slug='tristan-mclean')
        self.assertTrue(
            DivineRelationship.objects.filter(
                from_character__slug='briares',
                to_god__slug='kymopoleia',
                relationship_type='consort_of',
            ).exists()
        )
        self.assertTrue(
            DivineRelationship.objects.filter(
                from_character=tristan,
                to_character__slug='piper-mclean',
                relationship_type='parent_of',
            ).exists()
        )
        self.assertTrue(
            DivineRelationship.objects.filter(
                from_character__slug='marie-levesque',
                to_character__slug='hazel-levesque',
                relationship_type='parent_of',
            ).exists()
        )
        tlh = Book.objects.get(slug='the-lost-hero')
        for slug in ('khione', 'gaea', 'aeolus'):
            self.assertTrue(tlh.antagonist_records.filter(god__slug=slug).exists(), slug)
        self.assertTrue(tlh.antagonist_records.filter(character__slug='medea').exists())
        for slug in ('porphyrion', 'enceladus', 'lycaon'):
            self.assertTrue(tlh.antagonist_records.filter(monster__slug=slug).exists())
        self.assertTrue(tlh.antagonist_records.filter(character__slug='midas').exists())
        self.assertTrue(tlh.antagonist_records.filter(monster__slug='ma-gasket').exists())
        self.assertTrue(tlh.antagonist_records.filter(monster__slug='dylan').exists())
        lupa = God.objects.get(slug='lupa')
        self.assertNotIn(
            'the-son-of-neptune',
            lupa.books_appeared_in.values_list('slug', flat=True),
        )
        self.assertIn(
            'the-lost-hero',
            Character.objects.get(slug='clarisse-la-rue').books_appeared_in.values_list(
                'slug', flat=True
            ),
        )
        self.assertIn(
            'the-lost-hero',
            Creature.objects.get(slug='satyr').books_appeared_in.values_list('slug', flat=True),
        )
        terminus = God.objects.get(slug='terminus')
        self.assertTrue(lupa.roman_only)
        self.assertTrue(terminus.roman_only)
        self.assertEqual(lupa.affiliation, 'independent')
        self.assertEqual(terminus.affiliation, 'independent')
        self.assertEqual(God.objects.get(slug='thanatos').affiliation, 'chthonic')
        octavian = Character.objects.get(slug='octavian')
        self.assertEqual(octavian.character_type, 'legacy')
        self.assertFalse(
            DivineRelationship.objects.filter(
                relationship_type='parent_of', to_character=octavian
            ).exists()
        )
        self.assertEqual(
            Weapon.objects.get(slug='ivlivs').owner_primary_character.slug, 'jason-grace'
        )
        reyna_dagger = Weapon.objects.get(slug='reynas-dagger')
        self.assertEqual(reyna_dagger.owner_primary_character.slug, 'reyna-avila-ramirez-arellano')
        self.assertEqual(reyna_dagger.weapon_type, 'dagger')
        self.assertEqual(reyna_dagger.form, ['dagger'])
        self.assertEqual(reyna_dagger.abilities, ['destroys monsters'])
        self.assertIsNone(reyna_dagger.forged_by_notes)
        self.assertIsNone(reyna_dagger.origin_story)
        self.assertEqual(reyna_dagger.description, "Reyna's Imperial Gold dagger.")
        self.assertIsNone(Weapon.objects.get(slug='hazels-spatha').origin_story)
        frank_spear = Weapon.objects.get(slug='franks-spear')
        self.assertEqual(frank_spear.owner_primary_character.slug, 'frank-zhang')
        self.assertIsNone(frank_spear.owner_primary_god)
        self.assertIsNone(frank_spear.forged_by_notes)
        self.assertIsNone(Weapon.objects.get(slug='junos-gladius').forged_by_notes)
        reyna = Character.objects.get(slug='reyna-avila-ramirez-arellano')
        self.assertIn(
            'bellona',
            [parent['slug'] for parent in serialize_family(reyna)['parents']],
        )
        prophecy = Prophecy.objects.get(slug='the-prophecy-of-the-seven')
        self.assertEqual(prophecy.fulfilled_in.slug, 'the-blood-of-olympus')
        self.assertEqual(Monster.objects.count(), 52)
        self.assertEqual(
            Monster.objects.get(slug='cacus').first_appearance_book.slug,
            'percy-jackson-and-the-staff-of-hermes',
        )
        self.assertNotIn(
            'the-demigod-files',
            Monster.objects.get(slug='cacus').books_appeared_in.values_list('slug', flat=True),
        )
        self.assertEqual(Titan.objects.get(slug='iapetus').status, 'deceased')
        self.assertEqual(Creature.objects.count(), 35)
        for slug in (
            'porphyrion',
            'alcyoneus',
            'enceladus',
            'polybotes',
            'ephialtes',
            'otis',
            'clytius',
            'mimas',
            'orion',
            'periboia',
            'thoon',
            'lycaon',
            'arachne',
        ):
            self.assertEqual(Monster.objects.get(slug=slug).allegiance, 'gaea_army')
        self.assertEqual(Monster.objects.get(slug='damasen').allegiance, 'olympian_ally')
        self.assertIn(
            'gaea',
            [
                parent['slug']
                for parent in serialize_family(Monster.objects.get(slug='porphyrion'))['parents']
            ],
        )
        self.assertIn(
            'periboia',
            [
                child['slug']
                for child in serialize_family(Monster.objects.get(slug='porphyrion'))['children']
            ],
        )
        self.assertEqual(God.objects.get(slug='eros').roman_name, 'Cupid')
        festus = Monster.objects.get(slug='bronze-dragon')
        self.assertEqual(festus.name, 'Festus')
        self.assertEqual(festus.aliases, ['Bronze Dragon'])
        self.assertIn(
            'the-house-of-hades',
            festus.books_appeared_in.values_list('slug', flat=True),
        )
        self.assertEqual(Weapon.objects.get(slug='katoptris').weapon_type, 'dagger')
        self.assertEqual(
            Weapon.objects.get(slug='katoptris').owner_primary_character.slug, 'piper-mclean'
        )
        blood = Book.objects.get(slug='the-blood-of-olympus')
        self.assertFalse(blood.antagonist_records.filter(monster__slug='alcyoneus').exists())
        self.assertTrue(blood.antagonist_records.filter(monster__slug='orion').exists())
        self.assertTrue(blood.antagonist_records.filter(character__slug='bryce-lawrence').exists())
        alabaster = Character.objects.get(slug='alabaster-torrington')
        self.assertIn(
            'hecate',
            [parent['slug'] for parent in serialize_family(alabaster)['parents']],
        )
        helios = Titan.objects.get(slug='helios')
        tartarus = God.objects.get(slug='tartarus')
        amphitrite = God.objects.get(slug='amphitrite')
        poseidon = God.objects.get(slug='poseidon')
        kronos = Titan.objects.get(slug='kronos')
        gaea = God.objects.get(slug='gaea')
        self.assertTrue(
            {
                'the-lost-hero',
                'the-son-of-neptune',
                'the-mark-of-athena',
                'the-house-of-hades',
                'the-blood-of-olympus',
            }.issubset(set(gaea.books_appeared_in.values_list('slug', flat=True)))
        )
        phaethon = Character.objects.get(slug='phaethon')
        circe = God.objects.get(slug='circe')
        self.assertEqual(serialize_family(phaethon)['parents'][0]['slug'], 'helios')
        self.assertEqual(phaethon.divine_parent_titan.slug, 'helios')
        percy = Character.objects.get(slug='percy-jackson')
        self.assertEqual(percy.divine_parent.slug, 'poseidon')
        minotaur = Monster.objects.get(slug='minotaur')
        minotaur_family = serialize_family(minotaur)
        self.assertEqual(
            {(entity['type'], entity['slug']) for entity in minotaur_family['parents']},
            {('character', 'pasiphae'), ('creature', 'cretan-bull')},
        )
        self.assertEqual(
            {entity['slug'] for entity in minotaur_family['siblings']},
            {'ariadne', 'phaedra'},
        )
        self.assertIn(
            'minotaur',
            [
                entity['slug']
                for entity in serialize_family(Creature.objects.get(slug='cretan-bull'))['children']
            ],
        )
        self.assertEqual(helios.sacred_animals, ['rooster', 'white horses'])
        self.assertEqual(helios.sacred_plants, ['heliotrope'])
        rhea = Titan.objects.get(slug='rhea')
        self.assertEqual(rhea.sacred_animals, ['lion'])
        self.assertEqual(
            rhea.relationships_as_from.filter(relationship_type='parent_of').count(),
            6,
        )
        self.assertFalse(rhea.relationships_as_from.filter(relationship_type='child_of').exists())
        self.assertEqual(Titan.objects.get(slug='epimetheus').generation, 'younger_titan')
        self.assertEqual(Titan.objects.get(slug='epimetheus').alignment, 'kronos_army')
        for slug in ('metis', 'clymene', 'pleione', 'eurynome'):
            with self.subTest(titan=slug):
                titan = Titan.objects.get(slug=slug)
                self.assertEqual(titan.generation, 'younger_titan')
                self.assertEqual(titan.alignment, 'neutral')
                self.assertEqual(titan.status, 'immortal')
        self.assertEqual(Titan.objects.get(slug='eos').home, 'Sky / Palace of the Sun')
        self.assertSetEqual(
            set(God.objects.get(slug='zeus').children_demigods.values_list('slug', flat=True)),
            {
                'thalia-grace',
                'perseus',
                'heracles',
                'tantalus',
                'king-minos',
                'jason-grace',
            },
        )
        self.assertSetEqual(
            set(God.objects.get(slug='zeus').weapons.values_list('slug', flat=True)),
            {'master-lightning-bolt', 'aegis'},
        )
        self.assertSetEqual(
            set(kronos.weapons.values_list('slug', flat=True)),
            {'kronos-scythe', 'adamantine-scythe', 'backbiter'},
        )
        atlas = Titan.objects.get(slug='atlas')
        self.assertIn(
            'epimetheus',
            [
                sibling['slug']
                for sibling in TitanDetailSerializer(atlas).data['family']['siblings']
            ],
        )
        self.assertEqual(tartarus.tier, 'primordial')
        self.assertTrue(
            DivineRelationship.objects.filter(relationship_type='consort_of')
            .filter(
                Q(from_god=poseidon, to_god=amphitrite) | Q(from_god=amphitrite, to_god=poseidon)
            )
            .exists()
        )
        self.assertTrue(
            DivineRelationship.objects.filter(
                from_god=gaea,
                to_titan=kronos,
                relationship_type='parent_of',
            ).exists()
        )
        self.assertTrue(
            DivineRelationship.objects.filter(
                from_titan=helios,
                to_character=phaethon,
                relationship_type='parent_of',
            ).exists()
        )
        self.assertTrue(
            DivineRelationship.objects.filter(
                from_titan=helios,
                to_god=circe,
                relationship_type='parent_of',
            ).exists()
        )
        data_dir = Path(__file__).resolve().parents[3] / 'data'
        self.assertFalse(
            any('’' in path.read_text(encoding='utf-8') for path in data_dir.glob('*.json'))
        )
        self.assertFalse(any('[WARN]' in output for output in outputs))

        rerun_relationships = StringIO()
        call_command('seed_divine_relationships', stdout=rerun_relationships)

        self.assertEqual(DivineRelationship.objects.count(), 469)
        self.assertIn('Exists:', rerun_relationships.getvalue())

    def test_seed_titan_preserves_existing_url_when_source_url_is_missing(self):
        titan = make_titan(
            name='Atlas',
            home='Existing home',
            wiki_url='https://riordan.fandom.com/wiki/Existing_Atlas',
        )
        data = [{'name': 'Atlas'}]

        with TemporaryDirectory() as temp_dir:
            data_file = Path(temp_dir) / 'titans.json'
            data_file.write_text(json.dumps(data), encoding='utf-8')
            with patch('apps.divinities.management.commands.seed_titans.DATA_FILE', data_file):
                call_command('seed_titans', stdout=StringIO())

        titan.refresh_from_db()
        self.assertEqual(titan.wiki_url, 'https://riordan.fandom.com/wiki/Existing_Atlas')
        self.assertEqual(titan.home, 'Existing home')


class MissingRelationshipEntityWarningTests(TestCase):
    def test_one_symmetric_family_tuple_serializes_for_both_siblings(self):
        atlas = make_titan(name='Atlas')
        prometheus = make_titan(name='Prometheus')
        relationships = [
            {
                'from_type': 'titan',
                'from_slug': atlas.slug,
                'to_type': 'titan',
                'to_slug': prometheus.slug,
                'relationship_type': 'sibling_of',
            }
        ]

        with TemporaryDirectory() as temp_dir:
            data_file = Path(temp_dir) / 'family_relationships.json'
            data_file.write_text(json.dumps(relationships), encoding='utf-8')
            output = StringIO()
            with patch(
                'apps.divinities.management.commands.seed_divine_relationships.DATA_FILE',
                data_file,
            ):
                call_command('seed_divine_relationships', stdout=output)

        self.assertEqual(
            DivineRelationship.objects.filter(relationship_type='sibling_of').count(), 1
        )
        self.assertEqual(
            TitanDetailSerializer(atlas).data['family']['siblings'][0]['slug'], 'prometheus'
        )
        self.assertEqual(
            TitanDetailSerializer(prometheus).data['family']['siblings'][0]['slug'], 'atlas'
        )

    def test_unresolved_entity_warns_and_skips_only_the_relationship(self):
        data = [
            {
                'from_type': 'titan',
                'from_slug': 'missing-titan',
                'to_type': 'character',
                'to_slug': 'missing-character',
                'relationship_type': 'parent_of',
            }
        ]

        with TemporaryDirectory() as temp_dir:
            data_file = Path(temp_dir) / 'family_relationships.json'
            gods_file = Path(temp_dir) / 'gods.json'
            titans_file = Path(temp_dir) / 'titans.json'
            data_file.write_text(json.dumps(data), encoding='utf-8')
            gods_file.write_text('[]', encoding='utf-8')
            titans_file.write_text('[]', encoding='utf-8')
            output = StringIO()
            with (
                patch(
                    'apps.divinities.management.commands.seed_divine_relationships.DATA_FILE',
                    data_file,
                ),
                patch(
                    'apps.divinities.management.commands.seed_divine_relationships.GODS_FILE',
                    gods_file,
                ),
                patch(
                    'apps.divinities.management.commands.seed_divine_relationships.TITANS_FILE',
                    titans_file,
                ),
            ):
                call_command('seed_divine_relationships', stdout=output)

        self.assertEqual(DivineRelationship.objects.count(), 0)
        self.assertEqual(output.getvalue().count('[WARN]'), 2)
        self.assertIn("Unresolved titan 'missing-titan'", output.getvalue())
        self.assertIn("Unresolved character 'missing-character'", output.getvalue())


class MissingBookSlugWarningTests(TestCase):
    def test_missing_book_slugs_warn_and_skip_only_missing_references(self):
        valid_book = make_book(title='Valid Book', book_number=1)
        god = make_god(
            name='Zeus',
            first_appearance_book=valid_book,
            wiki_url='https://riordan.fandom.com/wiki/Existing_Zeus',
        )
        data = [
            {
                'name': 'Zeus',
                'first_appearance_book_slug': 'missing-book',
                'books_appeared_in_slugs': ['valid-book', 'missing-book'],
            }
        ]

        with TemporaryDirectory() as temp_dir:
            data_file = Path(temp_dir) / 'gods.json'
            data_file.write_text(json.dumps(data), encoding='utf-8')
            output = StringIO()
            with patch('apps.divinities.management.commands.seed_gods.DATA_FILE', data_file):
                call_command('seed_gods', stdout=output)

        god.refresh_from_db()
        self.assertEqual(god.first_appearance_book, valid_book)
        self.assertEqual(god.wiki_url, 'https://riordan.fandom.com/wiki/Existing_Zeus')
        self.assertEqual(list(god.books_appeared_in.all()), [valid_book])
        self.assertEqual(output.getvalue().count('Warning:'), 2)
        self.assertIn('Gods seeded: 0 created, 1 updated, 0 errors.', output.getvalue())
