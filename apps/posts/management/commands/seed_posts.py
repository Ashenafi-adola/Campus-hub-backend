from typing import ClassVar

from django.core.management.base import BaseCommand, CommandError
from django.utils.text import slugify

from apps.communities.models import Community
from apps.posts.models import Post


class Command(BaseCommand):
    help = "Seeds the database with 30 sample posts."

    posts: ClassVar[list[tuple[str, str, str]]] = [
        (
            "Looking for a calculus study group",
            "question",
            "Anyone interested in meeting weekly to work through problem sets?",
        ),
        (
            "Python project partners wanted",
            "question",
            "I am looking for classmates to build a small Python project together.",
        ),
        (
            "Campus garden volunteer day",
            "link",
            "The student garden is organizing a volunteer day this Saturday.",
        ),
        (
            "Share your favorite study spots",
            "question",
            "Where do you go on campus when you need a quiet place to focus?",
        ),
        (
            "Beginner-friendly robotics workshop",
            "question",
            "We are planning an introductory workshop for students new to robotics.",
        ),
        (
            "What should our next book club pick be?",
            "poll",
            "Suggest a book for our next group read.",
        ),
        (
            "Photography walk this weekend",
            "image",
            "Join us for a relaxed photo walk around campus this weekend.",
        ),
        (
            "Internship application advice",
            "question",
            "What helped you prepare a strong application for your first internship?",
        ),
        (
            "Free online machine learning course",
            "link",
            "Sharing a useful introductory course for anyone starting with machine learning.",
        ),
        (
            "Ideas for a campus sustainability project",
            "question",
            "What small changes could make our campus more sustainable?",
        ),
        (
            "Board game night sign-up",
            "question",
            "We are gathering players for a board game night in the student lounge.",
        ),
        (
            "Looking for a language exchange partner",
            "question",
            "I can help with English and would love to practice Spanish.",
        ),
        (
            "Student film screening volunteers",
            "question",
            "Our film society could use help setting up the next screening.",
        ),
        (
            "Share your latest music projects",
            "image",
            "What have you been working on lately? Share a track or tell us about it.",
        ),
        (
            "Tips for balancing classes and exercise",
            "question",
            "How do you fit movement into a busy class schedule?",
        ),
        (
            "Hackathon team forming",
            "question",
            "I am looking for teammates interested in building a useful campus app.",
        ),
        (
            "Favorite introductory astronomy resources",
            "question",
            "Share books, sites, or videos that helped you get into astronomy.",
        ),
        (
            "Community service opportunities this month",
            "link",
            "Here are a few local volunteer opportunities open to students.",
        ),
        (
            "Creative writing feedback exchange",
            "question",
            "Would anyone like to swap short pieces and give constructive feedback?",
        ),
        (
            "How do you organize lecture notes?",
            "question",
            "What note-taking system works best for you across different courses?",
        ),
        (
            "Campus five-a-side football",
            "question",
            "Looking for players for a friendly five-a-side game next week.",
        ),
        (
            "Design critique meetup",
            "question",
            "Bring a project or portfolio piece for a friendly peer review session.",
        ),
        (
            "Share a useful cybersecurity resource",
            "link",
            "What beginner-friendly resource helped you understand online security?",
        ),
        (
            "Student startup idea feedback",
            "question",
            "I have an idea for a campus-focused service and would value feedback.",
        ),
        (
            "Favorite biology lab study strategies",
            "question",
            "How do you prepare for practical exams and lab reports?",
        ),
        (
            "Commuter tips for rainy days",
            "question",
            "Any advice for getting around campus comfortably when it rains?",
        ),
        (
            "Local history walking tour",
            "question",
            "Would you join a student-led walking tour of local historical sites?",
        ),
        (
            "Share an art project in progress",
            "image",
            "Post a work in progress and tell us what inspired it.",
        ),
        (
            "AI ethics discussion meetup",
            "question",
            "Let us talk about practical questions in responsible AI over coffee.",
        ),
        (
            "What campus event should we host next?",
            "poll",
            "Suggest an event that would help students meet and learn from each other.",
        ),
    ]

    def handle(self, *args, **options):
        communities = list(Community.objects.select_related("creator").order_by("pk"))
        if not communities:
            raise CommandError(
                "Create or seed at least one community before seeding posts."
            )

        created_count = 0
        for index, (title, post_type, content) in enumerate(self.posts):
            community = communities[index % len(communities)]
            _, created = Post.objects.get_or_create(
                slug=slugify(title),
                defaults={
                    "author": community.creator,
                    "community": community,
                    "title": title,
                    "post_type": post_type,
                    "content": content,
                },
            )
            created_count += created

        self.stdout.write(
            self.style.SUCCESS(
                f"Created {created_count} posts from {len(self.posts)} seed entries."
            )
        )
