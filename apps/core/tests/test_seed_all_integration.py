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
        from apps.characters.models import Character
        from apps.divinities.models import DivineRelationship, God
        from apps.items.models import Weapon
        from apps.narrative.models import Book
        from apps.organizations.models import Faction

        octavian = Character.objects.get(slug='octavian')
        self.assertEqual(octavian.character_type, 'legacy')
        self.assertFalse(
            DivineRelationship.objects.filter(
                relationship_type='parent_of', to_character=octavian
            ).exists()
        )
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
        blood_of_olympus = Book.objects.get(slug='the-blood-of-olympus')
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
