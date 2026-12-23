"""Validate canonical seed JSON without accessing the database."""

import json
from collections import Counter
from pathlib import Path

from django.conf import settings
from django.core.exceptions import FieldDoesNotExist
from django.core.management.base import BaseCommand, CommandError

from apps.bestiary.management.commands.seed_creatures import (
    ENTITY_MODELS as CREATURE_ENTITY_MODELS,
)
from apps.bestiary.models import Creature, Monster
from apps.characters.models import Character, Power
from apps.core.choices import AFFILIATION_CHOICES
from apps.divinities.family import ENTITY_MODELS as FAMILY_ENTITY_MODELS
from apps.divinities.models import DivineRelationship, God, Titan
from apps.images.models import Image
from apps.items.models import Weapon
from apps.locations.models import Location
from apps.narrative.management.commands.seed_book_relationships import (
    ENTITY_MODELS as BOOK_RELATIONSHIP_ENTITY_MODELS,
)
from apps.narrative.management.commands.seed_events import ENTITY_MODELS as EVENT_ENTITY_MODELS
from apps.narrative.management.commands.seed_prophecies import (
    ENTITY_MODELS as PROPHECY_ENTITY_MODELS,
)
from apps.narrative.management.commands.seed_quests import ENTITY_MODELS as QUEST_ENTITY_MODELS
from apps.narrative.models import Book, Event, Prophecy, Quest
from apps.organizations.management.commands.seed_factions import (
    ENTITY_MODELS as FACTION_ENTITY_MODELS,
)
from apps.organizations.models import Cabin, Faction

# Entity names here follow the seed commands' typed-reference vocabulary.
ENTITY_MODELS = {
    'book': Book,
    'cabin': Cabin,
    'character': Character,
    'creature': Creature,
    'event': Event,
    'faction': Faction,
    'god': God,
    'location': Location,
    'monster': Monster,
    'prophecy': Prophecy,
    'quest': Quest,
    'titan': Titan,
    'weapon': Weapon,
}

FILE_MODELS = {
    'books.json': Book,
    'cabins.json': Cabin,
    'characters.json': Character,
    'creatures.json': Creature,
    'events.json': Event,
    'factions.json': Faction,
    'gods.json': God,
    'locations.json': Location,
    'monsters.json': Monster,
    'powers.json': Power,
    'prophecies.json': Prophecy,
    'quests.json': Quest,
    'titans.json': Titan,
    'weapons.json': Weapon,
}

# Explicit field-to-entity links mirror the lookups in seed commands.
SINGLE_REFERENCES = {
    'books.json': {'parent_collection_slug': ('book',)},
    'cabins.json': {
        'added_in_book_slug': ('book',),
        'deity_slug': ('god',),
        'head_counselor_slug': ('character',),
        'known_camper_slugs': ('character',),
    },
    'characters.json': {
        'books_appeared_in_slugs': ('book',),
        'empathy_link_slug': ('character',),
        'first_appearance_book_slug': ('book',),
        'divine_parent_slug': ('god', 'titan'),
        'mortal_parent_ref_slug': ('character',),
        'sibling_slugs': ('character',),
    },
    'gods.json': {
        'books_appeared_in_slugs': ('book',),
        'first_appearance_book_slug': ('book',),
        'weapon_slugs': ('weapon',),
    },
    'titans.json': {
        'books_appeared_in_slugs': ('book',),
        'first_appearance_book_slug': ('book',),
        'weapon_slugs': ('weapon',),
    },
    'locations.json': {
        'books_appeared_in_slugs': ('book',),
        'first_appearance_book_slug': ('book',),
        'earlier_mention_book_slug': ('book',),
        'controlled_by_character_slug': ('character',),
        'controlled_by_god_slug': ('god',),
        'controlled_by_monster_slug': ('monster',),
        'controlled_by_titan_slug': ('titan',),
    },
    'monsters.json': {
        'books_appeared_in_slugs': ('book',),
        'first_appearance_book_slug': ('book',),
    },
    'powers.json': {'character_slug': ('character',), 'divine_parent_slug': ('god', 'titan')},
    'weapons.json': {
        'books_appeared_in_slugs': ('book',),
        'first_appearance_book_slug': ('book',),
        'forged_by_character_slug': ('character',),
        'forged_by_god_slug': ('god',),
        'owner_primary_character_slug': ('character',),
        'owner_primary_god_slug': ('god',),
        'owner_primary_titan_slug': ('titan',),
    },
    'book_character_relationships.json': {'book_slug': ('book',), 'narrator_slugs': ('character',)},
    'monster_defeats.json': {
        'book_slug': ('book',),
        'monster_slug': ('monster',),
        'defeated_by_slug': ('character',),
        'god_slugs': ('god',),
    },
    'prophecies.json': {
        'books_relevant_to_slugs': ('book',),
        'delivered_by_slug': ('character', 'god'),
        'fulfilled_in_book_slug': ('book',),
    },
    'quests.json': {
        'book_slug': ('book',),
        'item_slugs': ('weapon',),
        'led_by_slug': ('character', 'god'),
        'location_slugs': ('location',),
        'monster_slugs': ('monster',),
        'prophecy_slug': ('prophecy',),
    },
    'events.json': {'book_slug': ('book',), 'location_slug': ('location',)},
    'factions.json': {
        'books_active_in_slugs': ('book',),
        'leader_character_slug': ('character',),
        'leader_god_slug': ('god',),
    },
    'family_relationships.json': {},
    'creatures.json': {
        'books_appeared_in_slugs': ('book',),
        'first_appearance_book_slug': ('book',),
    },
}
TYPED_REFERENCES = {
    'book_character_relationships.json': ('narrators', 'main_characters', 'antagonists'),
    'creatures.json': ('notable_members',),
    'events.json': ('participants', 'casualties'),
    'factions.json': ('members',),
    'prophecies.json': ('subjects',),
    'quests.json': ('participants', 'casualties'),
}
TYPED_ENTITY_MODELS = {
    'book_character_relationships.json': BOOK_RELATIONSHIP_ENTITY_MODELS,
    'creatures.json': CREATURE_ENTITY_MODELS,
    'events.json': EVENT_ENTITY_MODELS,
    'factions.json': FACTION_ENTITY_MODELS,
    'prophecies.json': PROPHECY_ENTITY_MODELS,
    'quests.json': QUEST_ENTITY_MODELS,
}
LIST_FILES = set(FILE_MODELS) | {
    'book_character_relationships.json',
    'family_relationships.json',
    'monster_defeats.json',
}
REQUIRED_FILES = LIST_FILES | {'image_gallery_overrides.json', 'images.json'}


def _choice_values(model, field_name):
    try:
        choices = model._meta.get_field(field_name).choices
    except FieldDoesNotExist:
        return None
    return {value for value, _label in choices} if choices else None


def _is_choice_value(value, choices):
    try:
        return value in choices
    except TypeError:
        return False


class Command(BaseCommand):
    help = 'Validate canonical seed JSON without querying the database.'

    def add_arguments(self, parser):
        parser.add_argument('--data-dir', type=Path, default=settings.BASE_DIR / 'data')

    def handle(self, *args, **options):
        data_dir = options['data_dir']
        errors = []
        payloads = {}
        for path in sorted(data_dir.glob('*.json')):
            try:
                payloads[path.name] = json.loads(path.read_text(encoding='utf-8'))
            except (OSError, json.JSONDecodeError) as exc:
                errors.append((path.name, '?', f'cannot read JSON: {exc}'))
        for filename in sorted(REQUIRED_FILES - payloads.keys()):
            errors.append((filename, '?', 'required seed file is missing'))

        for filename in sorted(LIST_FILES & payloads.keys()):
            rows = payloads[filename]
            if not isinstance(rows, list):
                errors.append((filename, '?', 'root must be a list'))
                continue
            for index, row in enumerate(rows):
                if not isinstance(row, dict):
                    errors.append((filename, str(index), 'record must be an object'))

        slugs = {}
        for filename, model in FILE_MODELS.items():
            rows = payloads.get(filename, [])
            if not isinstance(rows, list):
                continue
            values = [
                row.get('expected_slug')
                for row in rows
                if isinstance(row, dict) and isinstance(row.get('expected_slug'), str)
            ]
            counts = Counter(value for value in values if value)
            for index, row in enumerate(rows):
                if not isinstance(row, dict):
                    continue
                slug = row.get('expected_slug')
                if slug is not None and not isinstance(slug, str):
                    errors.append((filename, str(index), 'expected_slug must be a string'))
                    slug = None
                if slug:
                    slugs.setdefault(model, set()).add(slug)
                    if counts[slug] > 1:
                        errors.append((filename, slug, f'duplicate expected_slug {slug!r}'))
                for key, value in row.items():
                    valid = _choice_values(model, key)
                    if (
                        valid is not None
                        and value is not None
                        and not _is_choice_value(value, valid)
                    ):
                        errors.append(
                            (filename, slug or '?', f'{key} has invalid choice {value!r}')
                        )
                    if filename == 'characters.json' and key == 'affiliation':
                        allowed = {choice for choice, _label in AFFILIATION_CHOICES}
                        if not isinstance(value, list):
                            errors.append((filename, slug or '?', 'affiliation must be a list'))
                        else:
                            for item in value:
                                if not _is_choice_value(item, allowed):
                                    errors.append(
                                        (
                                            filename,
                                            slug or '?',
                                            f'affiliation has invalid choice {item!r}',
                                        )
                                    )

        # Build slug sets for every known reference target from their seed files.
        for model in ENTITY_MODELS.values():
            for filename, file_model in FILE_MODELS.items():
                rows = payloads.get(filename, [])
                if file_model is model and isinstance(rows, list):
                    slugs.setdefault(model, set()).update(
                        row.get('expected_slug')
                        for row in rows
                        if isinstance(row, dict) and isinstance(row.get('expected_slug'), str)
                    )

        for filename, fields in SINGLE_REFERENCES.items():
            for index, row in enumerate(
                payloads.get(filename, []) if isinstance(payloads.get(filename), list) else []
            ):
                if not isinstance(row, dict):
                    continue
                label = row.get('expected_slug') or row.get('book_slug') or str(index)
                for field, types in fields.items():
                    value = row.get(field)
                    if value is None:
                        continue
                    is_many = field.endswith('_slugs')
                    if (is_many and not isinstance(value, list)) or (
                        not is_many and not isinstance(value, str)
                    ):
                        errors.append((filename, label, f'{field} has invalid reference shape'))
                        continue
                    values = value if is_many else [value]
                    for slug in values:
                        if not isinstance(slug, str) or not any(
                            slug in slugs.get(ENTITY_MODELS[kind], set()) for kind in types
                        ):
                            errors.append(
                                (filename, label, f'{field} references unknown slug {slug!r}')
                            )

        family_rows = payloads.get('family_relationships.json', [])
        family_models = FAMILY_ENTITY_MODELS
        relationship_choices = _choice_values(DivineRelationship, 'relationship_type')
        for index, row in enumerate(family_rows if isinstance(family_rows, list) else []):
            if not isinstance(row, dict):
                continue
            if relationship_choices is not None and not _is_choice_value(
                row.get('relationship_type'), relationship_choices
            ):
                errors.append(
                    (
                        'family_relationships.json',
                        str(index),
                        f'relationship_type has invalid choice {row.get("relationship_type")!r}',
                    )
                )
            for prefix in ('from', 'to'):
                kind, slug = row.get(f'{prefix}_type'), row.get(f'{prefix}_slug')
                model = family_models.get(kind) if isinstance(kind, str) else None
                if (
                    model is None
                    or not isinstance(slug, str)
                    or slug not in slugs.get(model, set())
                ):
                    errors.append(
                        (
                            'family_relationships.json',
                            str(index),
                            f'{prefix}_type/{prefix}_slug references unknown entity {kind!r}:{slug!r}',
                        )
                    )

        for filename, arrays in TYPED_REFERENCES.items():
            allowed = TYPED_ENTITY_MODELS[filename]
            rows = payloads.get(filename, [])
            for index, row in enumerate(rows if isinstance(rows, list) else []):
                if not isinstance(row, dict):
                    continue
                label = row.get('expected_slug') or row.get('book_slug') or str(index)
                for field in arrays:
                    refs = row.get(field, [])
                    if refs is None:
                        refs = []
                    if not isinstance(refs, list):
                        errors.append((filename, label, f'{field} must be a list'))
                        continue
                    for ref in refs:
                        if not isinstance(ref, dict):
                            errors.append((filename, label, f'{field} entry must be an object'))
                            continue
                        kind, slug = ref.get('type'), ref.get('slug')
                        model = allowed.get(kind) if isinstance(kind, str) else None
                        if (
                            model is None
                            or not isinstance(slug, str)
                            or slug not in slugs.get(model, set())
                        ):
                            errors.append(
                                (
                                    filename,
                                    label,
                                    f'{field} references unknown entity {kind!r}:{slug!r}',
                                )
                            )

        books = payloads.get('books.json', [])
        books = books if isinstance(books, list) else []
        book_numbers = Counter(
            (row.get('series'), row.get('book_number'))
            for row in books
            if isinstance(row, dict)
            and isinstance(row.get('series'), str)
            and isinstance(row.get('book_number'), int)
            and not isinstance(row.get('book_number'), bool)
        )
        for row in books if isinstance(books, list) else []:
            if (
                isinstance(row, dict)
                and row.get('book_number') is not None
                and (
                    not isinstance(row.get('book_number'), int)
                    or isinstance(row.get('book_number'), bool)
                )
            ):
                errors.append(
                    (
                        'books.json',
                        row.get('expected_slug', '?'),
                        'book_number must be an integer or null',
                    )
                )
        for row in books if isinstance(books, list) else []:
            if (
                isinstance(row, dict)
                and isinstance(row.get('series'), str)
                and isinstance(row.get('book_number'), int)
                and not isinstance(row.get('book_number'), bool)
                and book_numbers[(row.get('series'), row['book_number'])] > 1
            ):
                errors.append(
                    (
                        'books.json',
                        row.get('expected_slug', '?'),
                        f'duplicate (series, book_number) {(row.get("series"), row["book_number"])!r}',
                    )
                )

        relationships = payloads.get('book_character_relationships.json', [])
        relationships_valid = isinstance(relationships, list) and all(
            isinstance(row, dict) for row in relationships
        )
        relationship_books = (
            [
                row.get('book_slug') if isinstance(row.get('book_slug'), str) else None
                for row in relationships
            ]
            if relationships_valid
            else []
        )
        if relationships_valid:
            for slug in sorted(slugs.get(Book, set()) - set(relationship_books)):
                errors.append(
                    ('book_character_relationships.json', slug, 'book has no relationship record')
                )
            for slug, count in Counter(relationship_books).items():
                if count != 1:
                    errors.append(
                        (
                            'book_character_relationships.json',
                            slug or '?',
                            f'book has {count} relationship records',
                        )
                    )
        for index, row in enumerate(relationships if isinstance(relationships, list) else []):
            if not isinstance(row, dict):
                continue
            narrators = row.get('narrators', [])
            if not isinstance(narrators, list):
                errors.append(
                    (
                        'book_character_relationships.json',
                        row.get('book_slug', str(index)),
                        'narrators must be a list',
                    )
                )
                narrators = []
            typed = [
                ref.get('slug')
                for ref in narrators
                if isinstance(ref, dict) and ref.get('type') == 'character'
            ]
            if row.get('narrator_slugs', []) != typed:
                errors.append(
                    (
                        'book_character_relationships.json',
                        row.get('book_slug', str(index)),
                        'narrator_slugs does not match Character narrators in order',
                    )
                )

        for filename, rows in payloads.items():
            if not isinstance(rows, list):
                continue
            for index, row in enumerate(rows):
                if not isinstance(row, dict):
                    continue
                appeared_in = row.get('books_appeared_in_slugs')
                if (
                    row.get('first_appearance_book_slug')
                    and isinstance(appeared_in, list)
                    and row['first_appearance_book_slug'] not in appeared_in
                ):
                    errors.append(
                        (
                            filename,
                            row.get('expected_slug', str(index)),
                            'first_appearance_book_slug is not in books_appeared_in_slugs',
                        )
                    )
                supported = set(SINGLE_REFERENCES.get(filename, {})) | {'expected_slug'}
                if filename == 'family_relationships.json':
                    supported |= {'from_slug', 'to_slug'}
                # Any slug-looking key not explicitly understood is a validator maintenance error.
                for key in row:
                    if key.endswith(('_slug', '_slugs')) and key not in supported:
                        errors.append(
                            (
                                filename,
                                row.get('expected_slug', str(index)),
                                f'validator does not check reference field {key}',
                            )
                        )
                    if (
                        isinstance(row[key], list)
                        and any(
                            isinstance(item, dict) and {'type', 'slug'} <= item.keys()
                            for item in row[key]
                        )
                        and key not in TYPED_REFERENCES.get(filename, ())
                    ):
                        errors.append(
                            (
                                filename,
                                row.get('expected_slug', str(index)),
                                f'validator does not check typed reference field {key}',
                            )
                        )

        image_types = {
            'books': Book,
            'cabins': Cabin,
            'characters': Character,
            'creatures': Creature,
            'events': Event,
            'factions': Faction,
            'gods': God,
            'locations': Location,
            'monsters': Monster,
            'prophecies': Prophecy,
            'quests': Quest,
            'titans': Titan,
            'weapons': Weapon,
        }
        overrides = payloads.get('image_gallery_overrides.json', {})
        if not isinstance(overrides, dict):
            errors.append(('image_gallery_overrides.json', '?', 'root must be an object'))
            overrides = {}
        for owner_type, entities in overrides.items():
            if not isinstance(entities, dict):
                errors.append(
                    (
                        'image_gallery_overrides.json',
                        str(owner_type),
                        'entity overrides must be an object',
                    )
                )
                continue
            model = image_types.get(owner_type) if isinstance(owner_type, str) else None
            for owner_slug in entities:
                if model is None or owner_slug not in slugs.get(model, set()):
                    errors.append(
                        (
                            'image_gallery_overrides.json',
                            owner_slug,
                            f'unknown image entity {owner_type}:{owner_slug}',
                        )
                    )
        images_data = payloads.get('images.json', {})
        if not isinstance(images_data, dict) or not isinstance(
            images_data.get('entities', []), list
        ):
            errors.append(('images.json', '?', 'entities must be a list'))
            image_records = []
        else:
            image_records = images_data.get('entities', [])
        power_rows = payloads.get('powers.json', [])
        power_rows = power_rows if isinstance(power_rows, list) else []
        power_names = {
            row.get('name') for row in power_rows if isinstance(row, dict) and row.get('name')
        }
        for index, record in enumerate(image_records):
            if not isinstance(record, dict):
                errors.append(('images.json', str(index), 'entity must be an object'))
                continue
            kind, slug = record.get('entity_type'), record.get('entity_slug')
            model = image_types.get(kind) if isinstance(kind, str) else None
            if kind == 'powers':
                power_name = record.get('entity_name')
                if not isinstance(power_name, str) or power_name not in power_names:
                    errors.append(
                        (
                            'images.json',
                            power_name or str(index),
                            f'unknown image entity powers:{power_name}',
                        )
                    )
            elif model is None:
                errors.append(
                    ('images.json', slug or str(index), f'unknown image entity type {kind}')
                )
            elif not slug or slug not in slugs.get(model, set()):
                errors.append(
                    ('images.json', slug or str(index), f'unknown image entity {kind}:{slug}')
                )
            image_rows = record.get('images', [])
            if not isinstance(image_rows, list):
                errors.append(('images.json', slug or str(index), 'images must be a list'))
                continue
            for image_index, image in enumerate(image_rows):
                if not isinstance(image, dict):
                    errors.append(
                        (
                            'images.json',
                            slug or str(index),
                            f'images[{image_index}] must be an object',
                        )
                    )
                    continue
                for field, value in image.items():
                    valid = _choice_values(Image, field)
                    if (
                        valid is not None
                        and value is not None
                        and not _is_choice_value(value, valid)
                    ):
                        errors.append(
                            (
                                'images.json',
                                slug or str(index),
                                f'images[{image_index}].{field} has invalid choice {value!r}',
                            )
                        )

        for filename, slug, message in errors:
            self.stderr.write(f'[ERROR] {filename} {slug}: {message}')
        self.stdout.write(f'Validation complete: {len(errors)} error(s).')
        if errors:
            raise CommandError(f'Seed data validation failed with {len(errors)} error(s).')
