import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from apps.narrative.models import Event, EventCasualty
from tests.makers import make_event


class SeedEventsCommandTests(TestCase):
    seed_commands = (
        'seed_books',
        'seed_gods',
        'seed_titans',
        'seed_characters',
        'seed_monsters',
        'seed_locations',
        'seed_events',
    )

    def seed_all(self):
        outputs = []
        for command in self.seed_commands:
            output = StringIO()
            call_command(command, stdout=output)
            outputs.append(output.getvalue())
        return outputs

    def test_seed_events_resolves_references_and_is_idempotent(self):
        outputs = self.seed_all()

        self.assertEqual(Event.objects.count(), 63)
        self.assertEqual(Event.objects.filter(wiki_url__isnull=False).count(), 29)
        self.assertEqual(
            Event.objects.get(slug='battle-of-the-st-louis-arch').wiki_url,
            'https://riordan.fandom.com/wiki/The_Last_Olympian#The_River_Styx',
        )
        self.assertEqual(EventCasualty.objects.count(), 24)
        self.assertEqual(
            sum(event.participant_characters.count() for event in Event.objects.all()),
            254,
        )
        self.assertFalse(any('*' in (event.description or '') for event in Event.objects.all()))
        output = outputs[-1]
        self.assertNotIn('[WARN]', output)
        self.assertNotIn("Unresolved location 'land-without-rain'", output)
        self.assertFalse(any('[WARN]' in value for value in outputs[:-1]))

        titanomachy = Event.objects.get(slug='first-titanomachy')
        self.assertEqual(titanomachy.in_universe_timeframe, 'Ancient Mythological Era')
        self.assertEqual(titanomachy.date_precision, 'mythological_era')
        self.assertEqual(titanomachy.chronology_order, 10)
        self.assertIn('koios', titanomachy.participant_titans.values_list('slug', flat=True))
        self.assertIn('krios', titanomachy.participant_titans.values_list('slug', flat=True))
        self.assertIn('kampe', titanomachy.participant_monsters.values_list('slug', flat=True))
        kampe_casualty = titanomachy.casualty_records.get(casualty_monster__slug='kampe')
        self.assertEqual(kampe_casualty.casualty_monster.name, 'Kampê')

        times_square = Event.objects.get(slug='battle-of-times-square')
        self.assertEqual(times_square.book.slug, 'percy-jackson-and-the-singer-of-apollo')
        self.assertIn('celedon', times_square.participant_characters.values_list('slug', flat=True))
        self.assertFalse(times_square.participant_monsters.filter(slug='celedon').exists())

        aquarium = Event.objects.get(slug='skirmish-at-the-georgia-aquarium')
        aquarium_participants = set(aquarium.participant_characters.values_list('slug', flat=True))
        self.assertNotIn('annabeth-chase', aquarium_participants)
        self.assertIn('gleeson-hedge', aquarium_participants)
        chrysaor = Event.objects.get(slug='ambush-by-chrysaor')
        self.assertIn(
            'annabeth-chase', chrysaor.participant_characters.values_list('slug', flat=True)
        )
        fort_sumter = Event.objects.get(slug='battle-of-fort-sumter')
        self.assertIn(
            'reyna-avila-ramirez-arellano',
            fort_sumter.participant_characters.values_list('slug', flat=True),
        )
        house_of_hades = Event.objects.get(slug='battle-of-the-house-of-hades')
        house_participants = set(
            house_of_hades.participant_characters.values_list('slug', flat=True)
        )
        self.assertNotIn('reyna-avila-ramirez-arellano', house_participants)
        self.assertTrue({'percy-jackson', 'annabeth-chase'} <= house_participants)

        ithaca_skirmish = Event.objects.get(slug='skirmish-at-ithaca')
        self.assertEqual(ithaca_skirmish.location.slug, 'odysseus-palace')
        sparta = Event.objects.get(slug='battle-of-sparta')
        self.assertEqual(sparta.location.slug, 'temple-of-fear')
        sparta_participants = set(sparta.participant_characters.values_list('slug', flat=True))
        self.assertIn('annabeth-chase', sparta_participants)
        self.assertNotIn('leo-valdez', sparta_participants)
        cure = Event.objects.get(slug='acquisition-of-the-physicians-cure')
        cure_participants = set(cure.participant_characters.values_list('slug', flat=True))
        self.assertIn('jason-grace', cure_participants)
        self.assertNotIn('frank-zhang', cure_participants)
        buford = Event.objects.get(slug='confrontation-at-buford')
        self.assertEqual(buford.location.slug, 'buford-south-carolina')
        self.assertTrue(
            buford.casualty_records.filter(casualty_character__slug='bryce-lawrence').exists()
        )
        acropolis = Event.objects.get(slug='battle-of-the-acropolis')
        self.assertFalse(
            acropolis.participant_monsters.filter(slug__in=('alcyoneus', 'hippolytos')).exists()
        )
        self.assertFalse(
            acropolis.casualty_records.filter(
                casualty_monster__slug__in=('alcyoneus', 'hippolytos')
            ).exists()
        )

        sacrifice_event = Event.objects.get(slug='destruction-of-the-talos-automaton')
        self.assertEqual(sacrifice_event.location.slug, 'land-without-rain')
        beckendorfs_sacrifice = Event.objects.get(slug='beckendorfs-sacrifice')
        self.assertEqual(beckendorfs_sacrifice.in_universe_timeframe, 'August 12 (Percy Age 15)')
        self.assertEqual(beckendorfs_sacrifice.date_precision, 'exact')
        self.assertEqual(beckendorfs_sacrifice.chronology_order, 170)

        rerun = StringIO()
        call_command('seed_events', stdout=rerun)
        self.assertEqual(Event.objects.count(), 63)
        self.assertEqual(EventCasualty.objects.count(), 24)
        self.assertIn('63 updated', rerun.getvalue())

    def test_null_wiki_url_does_not_clear_existing_event_url(self):
        event = make_event(
            name='First Titanomachy',
            wiki_url='https://riordan.fandom.com/wiki/Existing_Event',
        )
        entry = {
            'name': event.name,
            'expected_slug': event.slug,
            'event_type': 'battle',
            'wiki_url': None,
        }
        with TemporaryDirectory() as directory:
            data_file = Path(directory) / 'events.json'
            data_file.write_text(json.dumps([entry]), encoding='utf-8')
            output = StringIO()
            with patch('apps.narrative.management.commands.seed_events.DATA_FILE', data_file):
                call_command('seed_events', stdout=output)

        self.assertIn('Events seeded: 0 created, 1 updated, 0 errors.', output.getvalue())
        self.assertNotIn('[WARN]', output.getvalue())

        event.refresh_from_db()
        self.assertEqual(event.wiki_url, 'https://riordan.fandom.com/wiki/Existing_Event')

    def test_unresolved_references_warn_and_are_skipped(self):
        entry = {
            'name': 'Unresolved Event',
            'expected_slug': 'unresolved-event',
            'event_type': 'battle',
            'book_slug': 'missing-book',
            'location_slug': 'missing-location',
            'participants': [{'type': 'monster', 'slug': 'missing-monster'}],
            'casualties': [{'type': 'character', 'slug': 'missing-character'}],
        }
        with TemporaryDirectory() as directory:
            data_file = Path(directory) / 'events.json'
            data_file.write_text(json.dumps([entry]), encoding='utf-8')
            output = StringIO()
            with patch('apps.narrative.management.commands.seed_events.DATA_FILE', data_file):
                call_command('seed_events', stdout=output)

        event = Event.objects.get(slug='unresolved-event')
        self.assertIsNone(event.book)
        self.assertIsNone(event.location)
        self.assertEqual(event.participant_monsters.count(), 0)
        self.assertEqual(event.casualty_records.count(), 0)
        self.assertEqual(output.getvalue().count('[WARN]'), 4)
        self.assertIn('0 errors', output.getvalue())
