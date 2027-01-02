from io import StringIO

from django.apps import apps
from django.core.management import call_command
from django.test import TestCase


class SeedAllIntegrationTests(TestCase):
    def test_seed_all_is_warning_free_and_idempotent(self):
        seeded_model_labels = {
            'bestiary.Creature',
            'bestiary.CreatureMember',
            'bestiary.Monster',
            'bestiary.MonsterDefeat',
            'characters.Character',
            'characters.Power',
            'divinities.DivineRelationship',
            'divinities.God',
            'divinities.Titan',
            'images.Image',
            'items.Weapon',
            'items.WeaponImage',
            'locations.Location',
            'locations.LocationImage',
            'characters.CharacterImage',
            'divinities.GodImage',
            'divinities.TitanImage',
            'bestiary.MonsterImage',
            'narrative.BookImage',
            'narrative.Book',
            'narrative.BookAntagonist',
            'narrative.BookMainCharacter',
            'narrative.BookNarrator',
            'narrative.Event',
            'narrative.EventCasualty',
            'narrative.Prophecy',
            'narrative.ProphecySubject',
            'narrative.Quest',
            'narrative.QuestCasualty',
            'narrative.QuestParticipant',
            'organizations.Cabin',
            'watson.SearchEntry',
            'organizations.Faction',
            'organizations.FactionMember',
        }
        models = [apps.get_model(label) for label in sorted(seeded_model_labels)]

        first_output = StringIO()
        call_command('seed_all', stdout=first_output, stderr=first_output)
        self.assertNotIn('[WARN]', first_output.getvalue())
        from apps.bestiary.models import Creature, Monster
        from apps.characters.models import Character
        from apps.divinities.models import DivineRelationship, God, Titan
        from apps.items.models import Weapon
        from apps.locations.models import Location
        from apps.narrative.models import Book
        from apps.organizations.models import Faction

        apollo_books = set(
            God.objects.get(slug='apollo').books_appeared_in.values_list('slug', flat=True)
        )
        self.assertNotIn('the-lightning-thief', apollo_books)
        hades_books = set(
            God.objects.get(slug='hades').books_appeared_in.values_list('slug', flat=True)
        )
        self.assertIn('the-titans-curse', hades_books)
        self.assertNotIn('the-battle-of-the-labyrinth', hades_books)
        riptide_books = set(
            Weapon.objects.get(slug='riptide').books_appeared_in.values_list('slug', flat=True)
        )
        self.assertTrue(
            {
                'percy-jackson-and-the-stolen-chariot',
                'percy-jackson-and-the-bronze-dragon',
                'percy-jackson-and-the-sword-of-hades',
            }
            <= riptide_books
        )
        self.assertNotIn('the-demigod-files', riptide_books)
        self.assertIn(
            'the-lightning-thief',
            Creature.objects.get(slug='pegasus').books_appeared_in.values_list('slug', flat=True),
        )
        self.assertIn(
            'the-titans-curse',
            Character.objects.get(slug='phoebe-hunter').books_appeared_in.values_list(
                'slug', flat=True
            ),
        )
        self.assertEqual(
            Monster.objects.get(slug='nemean-lion').first_appearance_book.slug,
            'the-lightning-thief',
        )
        self.assertIsNone(God.objects.get(slug='hebe').first_appearance_book)
        self.assertEqual(
            Character.objects.get(slug='orpheus').first_appearance_book.slug,
            'percy-jacksons-greek-heroes',
        )
        self.assertEqual(Titan.objects.get(slug='krios').status, 'deceased')
        self.assertEqual(Location.objects.get(slug='brooklyn-zoo').name, 'Staten Island Zoo')

        octavian = Character.objects.get(slug='octavian')
        self.assertEqual(octavian.character_type, 'legacy')
        self.assertFalse(
            DivineRelationship.objects.filter(
                relationship_type='parent_of', to_character=octavian
            ).exists()
        )
        for character_slug in ('octavian', 'dakota'):
            books = Character.objects.get(slug=character_slug).books_appeared_in.values_list(
                'slug', flat=True
            )
            self.assertIn('the-house-of-hades', books)
        gwen = Character.objects.get(slug='gwen')
        self.assertSetEqual(
            set(gwen.books_appeared_in.values_list('slug', flat=True)), {'the-son-of-neptune'}
        )
        self.assertIn(
            'the-blood-of-olympus',
            God.objects.get(slug='terminus').books_appeared_in.values_list('slug', flat=True),
        )
        for slug in ('annabeth-chase', 'leo-valdez', 'piper-mclean'):
            self.assertIn(
                'the-son-of-neptune',
                Character.objects.get(slug=slug).books_appeared_in.values_list('slug', flat=True),
            )
        buford_books = set(
            Character.objects.get(slug='buford').books_appeared_in.values_list('slug', flat=True)
        )
        self.assertTrue(
            {'the-mark-of-athena', 'the-house-of-hades', 'the-blood-of-olympus'} <= buford_books
        )
        hylla = Character.objects.get(slug='hylla-ramirez-arellano')
        self.assertEqual(hylla.first_appearance_book.slug, 'the-sea-of-monsters')
        self.assertIn('the-sea-of-monsters', hylla.books_appeared_in.values_list('slug', flat=True))
        for slug in ('lupa', 'terminus'):
            self.assertTrue(God.objects.get(slug=slug).roman_only)
        self.assertEqual(
            Faction.objects.get(slug='camp-jupiter').leader_character.slug,
            'reyna-avila-ramirez-arellano',
        )
        self.assertEqual(
            Faction.objects.get(slug='twelfth-legion').leader_character.slug,
            'reyna-avila-ramirez-arellano',
        )
        self.assertIn(
            'octavian',
            Faction.objects.get(slug='camp-jupiter').members.values_list('slug', flat=True),
        )
        self.assertEqual(
            Weapon.objects.get(slug='ivlivs').owner_primary_character.slug, 'jason-grace'
        )
        son_of_neptune = Book.objects.get(slug='the-son-of-neptune')
        blood_of_olympus = Book.objects.get(slug='the-blood-of-olympus')
        self.assertIn(octavian, son_of_neptune.main_characters.all())
        self.assertIn(octavian, blood_of_olympus.main_characters.all())
        self.assertTrue(blood_of_olympus.antagonist_records.filter(character=octavian).exists())
        framework_apps = {'admin', 'auth', 'contenttypes', 'sessions'}
        populated_model_labels = {
            model._meta.label
            for model in apps.get_models()
            if model._meta.managed
            and model._meta.app_label not in framework_apps
            and (
                model.all_objects.exists()
                if hasattr(model, 'all_objects')
                else model.objects.exists()
            )
        }
        self.assertSetEqual(populated_model_labels, seeded_model_labels)
        first_counts = {
            model._meta.label: model.all_objects.count()
            if hasattr(model, 'all_objects')
            else model.objects.count()
            for model in models
        }

        second_output = StringIO()
        call_command('seed_all', stdout=second_output, stderr=second_output)
        self.assertNotIn('[WARN]', second_output.getvalue())
        second_counts = {
            model._meta.label: model.all_objects.count()
            if hasattr(model, 'all_objects')
            else model.objects.count()
            for model in models
        }
        self.assertEqual(second_counts, first_counts)
