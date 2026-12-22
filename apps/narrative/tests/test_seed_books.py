from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from apps.narrative.models import Book


class SeedBooksCommandTests(TestCase):
    def test_seed_creates_canonical_books_and_collection_links(self):
        call_command('seed_books', stdout=StringIO())

        self.assertEqual(Book.objects.count(), 22)
        collection = Book.objects.get(slug='the-demigod-files')
        self.assertEqual(collection.book_type, 'short_story_collection')
        self.assertEqual(collection.included_stories.count(), 3)
        diaries = Book.objects.get(slug='the-demigod-diaries')
        self.assertEqual(diaries.included_stories.count(), 4)
        self.assertEqual(
            set(diaries.included_stories.values_list('slug', flat=True)),
            {
                'the-diary-of-luke-castellan',
                'percy-jackson-and-the-staff-of-hermes',
                'leo-valdez-and-the-quest-for-buford',
                'son-of-magic',
            },
        )

        sword = Book.objects.get(slug='percy-jackson-and-the-sword-of-hades')
        self.assertEqual(sword.parent_collection, collection)
        self.assertIn('Persephone', sword.synopsis)
        self.assertEqual(
            Book.objects.get(title="The Titan's Curse").slug,
            'the-titans-curse',
        )
        self.assertEqual(
            Book.objects.get(slug='the-lightning-thief').wiki_url,
            'https://riordan.fandom.com/wiki/The_Lightning_Thief',
        )
        self.assertEqual(
            Book.objects.get(slug='percy-jackson-and-the-singer-of-apollo').wiki_url,
            'https://riordan.fandom.com/wiki/Percy_Jackson_and_the_Singer_of_Apollo',
        )
        self.assertEqual(Book.objects.filter(wiki_url__isnull=False).count(), 9)
        hoo_books = list(Book.objects.filter(series='heroes_of_olympus').order_by('book_number'))
        self.assertEqual(
            [book.slug for book in hoo_books],
            [
                'the-lost-hero',
                'the-son-of-neptune',
                'the-mark-of-athena',
                'the-house-of-hades',
                'the-blood-of-olympus',
            ],
        )

    def test_seed_preserves_existing_url_when_source_url_is_missing(self):
        book = Book.objects.create(
            title='Percy Jackson and the Stolen Chariot',
            series='companion',
            book_number=2,
            book_type='short_story',
            wiki_url='https://riordan.fandom.com/wiki/Verified_Stolen_Chariot',
        )

        call_command('seed_books', stdout=StringIO())

        book.refresh_from_db()
        self.assertEqual(
            book.wiki_url,
            'https://riordan.fandom.com/wiki/Verified_Stolen_Chariot',
        )

    def test_seed_is_idempotent(self):
        call_command('seed_books', stdout=StringIO())
        call_command('seed_books', stdout=StringIO())

        self.assertEqual(Book.objects.count(), 22)
        self.assertEqual(
            Book.objects.filter(parent_collection__slug='the-demigod-files').count(),
            3,
        )
        self.assertEqual(
            Book.objects.filter(parent_collection__slug='the-demigod-diaries').count(),
            4,
        )
