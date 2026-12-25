from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from apps.characters.models import Character
from apps.divinities.models import God, Titan
from apps.items.models import Weapon


class WeaponSeedCommandTests(TestCase):
    def test_seed_weapons_resolves_relationships_and_is_idempotent(self):
        bow = Weapon.objects.create(
            name='Bow of Heracles', wiki_url='https://riordan.fandom.com/wiki/Verified_Bow'
        )
        outputs = []
        for command in (
            'seed_books',
            'seed_gods',
            'seed_titans',
            'seed_characters',
            'seed_items',
        ):
            output = StringIO()
            call_command(command, stdout=output)
            outputs.append(output.getvalue())

        self.assertEqual(Weapon.objects.count(), 72)
        self.assertEqual(Weapon.objects.filter(wiki_url__isnull=False).count(), 54)
        heras_cage = Weapon.objects.get(slug='heras-cage')
        self.assertIsNone(heras_cage.forged_by)
        self.assertIsNone(heras_cage.forged_by_notes)
        self.assertEqual(heras_cage.owner_history, [])
        hedges_club = Weapon.objects.get(slug='hedges-club')
        self.assertIsNone(hedges_club.forged_by_notes)
        self.assertEqual(
            Weapon.objects.get(slug='riptide').wiki_url,
            'https://riordan.fandom.com/wiki/Riptide',
        )
        bow.refresh_from_db()
        self.assertEqual(bow.wiki_url, 'https://riordan.fandom.com/wiki/Verified_Bow')
        self.assertFalse(any('[WARN]' in output for output in outputs))

        kronos = Titan.objects.get(slug='kronos')
        kronos_scythe = Weapon.objects.get(slug='kronos-scythe')
        adamantine_scythe = Weapon.objects.get(slug='adamantine-scythe')
        self.assertEqual(kronos_scythe.owner_primary_titan, kronos)
        self.assertEqual(adamantine_scythe.owner_primary_titan, kronos)
        self.assertEqual(adamantine_scythe.material, 'flint')

        daedalus = Character.objects.get(slug='daedalus')
        tyson = Character.objects.get(slug='tyson')
        ariadnes_string = Weapon.objects.get(slug='ariadnes-string')
        tysons_shield = Weapon.objects.get(slug='tysons-shield')
        self.assertEqual(ariadnes_string.forged_by_character, daedalus)
        self.assertEqual(tysons_shield.forged_by_character, tyson)

        golden_celedon = Weapon.objects.get(slug='golden-celedon')
        apollo = God.objects.get(slug='apollo')
        self.assertEqual(golden_celedon.owner_primary_god, apollo)
        self.assertEqual(golden_celedon.material, 'gold')

        thermos = Weapon.objects.get(slug='thermos-of-winds')
        self.assertEqual(thermos.owner_primary_character.slug, 'percy-jackson')
        circes_wand = Weapon.objects.get(slug='circes-wand')
        self.assertEqual(circes_wand.weapon_type, 'magical_item')
        self.assertEqual(circes_wand.material, 'enchanted')
        self.assertEqual(circes_wand.owner_primary_god.slug, 'circe')
        conch = Weapon.objects.get(slug='conch-shell-trumpet')
        self.assertEqual(conch.weapon_type, 'artifact')
        self.assertEqual(conch.material, 'enchanted')
        golden_sickle = Weapon.objects.get(slug='golden-sickle')
        self.assertEqual(golden_sickle.weapon_type, 'scythe')
        self.assertIsNone(golden_sickle.forged_by)
        war_chariot = Weapon.objects.get(slug='war-chariot')
        self.assertEqual(war_chariot.owner_primary_god.slug, 'ares')
        self.assertIsNone(war_chariot.owner_primary_character)
        cap = Weapon.objects.get(slug='cap-of-invisibility')
        self.assertEqual(cap.owner_primary_god.slug, 'hades')
        shield = Weapon.objects.get(slug='bronze-shield')
        self.assertEqual(shield.owner_primary_character.slug, 'perseus')
        self.assertEqual(shield.forged_by.slug, 'athena')
        reyna_cloak = Weapon.objects.get(slug='reynas-cloak')
        self.assertEqual(reyna_cloak.weapon_type, 'magical_item')
        self.assertEqual(reyna_cloak.owner_primary_character.slug, 'reyna-avila-ramirez-arellano')
        self.assertIsNone(reyna_cloak.forged_by)
        self.assertFalse(reyna_cloak.passes_through_mortals)
        self.assertEqual(
            reyna_cloak.abilities,
            ['shields its wearer from an explosion', 'burns Orion as she strangles him'],
        )

        rerun = StringIO()
        call_command('seed_items', stdout=rerun)
        self.assertEqual(Weapon.objects.count(), 72)
        self.assertIn('72 updated', rerun.getvalue())
