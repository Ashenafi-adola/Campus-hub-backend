from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import EmailVerificationOTP
from apps.comments.models import Comment
from apps.communities.models import Category, Community, CommunityMember
from apps.posts.models import Post

User = get_user_model()


class Command(BaseCommand):
    help = "Seed realistic demo records for every CampusHub application."

    @transaction.atomic
    def handle(self, *args, **options):
        users = self.seed_users()
        categories = self.seed_categories()
        communities = self.seed_communities(users, categories)
        posts = self.seed_posts(users, communities)
        comments = self.seed_comments(users, posts)
        self.seed_votes(users, posts, comments)

        self.stdout.write(
            self.style.SUCCESS(
                "Demo data is ready: "
                f"{User.objects.count()} users, "
                f"{EmailVerificationOTP.objects.count()} verification records, "
                f"{Category.objects.count()} categories, "
                f"{Community.objects.count()} communities, "
                f"{CommunityMember.objects.count()} memberships, "
                f"{Post.objects.count()} posts, "
                f"{Comment.objects.count()} comments."
            )
        )
        self.stdout.write("Demo account password: CampusHubDemo2026!")

    def seed_categories(self):
        records = [
            (
                "Computer Science",
                "Programming, computing courses, software projects, and technology.",
            ),
            (
                "Engineering and Robotics",
                "Hands-on engineering, electronics, makerspaces, and robotics.",
            ),
            (
                "Environment and Sustainability",
                "Campus sustainability, conservation, and environmental projects.",
            ),
            (
                "Biology and Health",
                "Biology, health sciences, laboratory work, and public health.",
            ),
            (
                "Arts and Design",
                "Creative practice, visual arts, design, and portfolio development.",
            ),
            (
                "Career Development",
                "Internships, job applications, interviews, and professional growth.",
            ),
            (
                "Social and Recreation",
                "Books, games, meetups, and other ways to connect on campus.",
            ),
            (
                "Physics and Mathematics",
                "Physics, mathematics, problem solving, and study support.",
            ),
        ]
        categories = []
        for name, description in records:
            category, _ = Category.objects.update_or_create(
                slug=name.lower().replace(" ", "-"),
                defaults={"name": name, "description": description},
            )
            categories.append(category)
        return categories

    def seed_users(self):
        records = [
            (
                "maya.chen",
                "Maya",
                "Chen",
                "Computer science student building accessible campus tools.",
            ),
            (
                "jordan.patel",
                "Jordan",
                "Patel",
                "Mechanical engineering student and robotics club volunteer.",
            ),
            (
                "amina.hassan",
                "Amina",
                "Hassan",
                "Biology major interested in urban gardens and public health.",
            ),
            (
                "leo.martinez",
                "Leo",
                "Martinez",
                "Design student who enjoys photography and community projects.",
            ),
            (
                "priya.nair",
                "Priya",
                "Nair",
                "Economics student sharing internship and study advice.",
            ),
            (
                "sam.williams",
                "Sam",
                "Williams",
                "Literature student, peer tutor, and enthusiastic board gamer.",
            ),
            (
                "noah.kim",
                "Noah",
                "Kim",
                "Physics student who spends weekends on the climbing wall.",
            ),
            (
                "ella.brooks",
                "Ella",
                "Brooks",
                "Environmental science student working on campus sustainability.",
            ),
        ]
        users = []
        for username, first_name, last_name, bio in records:
            user, created = User.objects.get_or_create(
                email=f"{username}@example.edu",
                defaults={
                    "username": username,
                    "first_name": first_name,
                    "last_name": last_name,
                    "bio": bio,
                    "is_verified": True,
                },
            )
            if created:
                user.set_password("CampusHubDemo2026!")
                user.save(update_fields=["password"])
            users.append(user)

            EmailVerificationOTP.objects.get_or_create(
                user=user,
                defaults={
                    "code": make_password("000000"),
                    "is_used": True,
                    "is_active": False,
                },
            )
        return users

    def seed_communities(self, users, categories):
        records = [
            (
                "Computer Science Study Hall",
                "A friendly space for course questions, project partners, and practical programming advice.",
                0,
                True,
                0,
                [
                    "Be respectful and welcoming to learners at every level.",
                    "Do not share exam answers or restricted course materials.",
                ],
                "#2563EB",
            ),
            (
                "Campus Makers and Robotics",
                "Build nights, beginner-friendly electronics, robotics competitions, and workshop notes.",
                1,
                False,
                1,
                [
                    "Follow makerspace safety guidance.",
                    "Credit collaborators when sharing projects.",
                ],
                "#EA580C",
            ),
            (
                "Green Campus Collective",
                "Students sharing realistic ideas for a cleaner, greener, more welcoming campus.",
                7,
                True,
                2,
                [
                    "Keep discussions constructive and evidence-informed.",
                    "Respect shared campus spaces during activities.",
                ],
                "#16A34A",
            ),
            (
                "Biology and Health Sciences",
                "Study support and conversations for students exploring biology, labs, and health.",
                2,
                False,
                3,
                [
                    "Protect personal and confidential health information.",
                    "Distinguish personal experience from professional advice.",
                ],
                "#DC2626",
            ),
            (
                "Creative Arts Exchange",
                "A place to share works in progress, find collaborators, and get thoughtful feedback.",
                3,
                False,
                4,
                [
                    "Ask before giving critique, and keep feedback constructive.",
                    "Credit artists and sources when sharing work.",
                ],
                "#9333EA",
            ),
            (
                "Internships and Career Prep",
                "Peer advice on applications, interviews, portfolios, and first internships.",
                4,
                True,
                5,
                [
                    "Do not post private application or employer information.",
                    "Keep advice supportive and honest.",
                ],
                "#0891B2",
            ),
            (
                "Books, Games, and Good Company",
                "Low-pressure meetups for readers, tabletop gamers, and curious people.",
                5,
                False,
                6,
                [
                    "Make meetups inclusive and beginner-friendly.",
                    "Respect spoilers and other members' preferences.",
                ],
                "#DB2777",
            ),
            (
                "Physics Problem Solvers",
                "Work through concepts together and make the hard problem sets less lonely.",
                6,
                False,
                7,
                [
                    "Explain your reasoning and encourage collaborative learning.",
                    "Do not share solutions to restricted assessments.",
                ],
                "#4F46E5",
            ),
        ]
        communities = []
        for (
            name,
            description,
            creator_index,
            featured,
            category_index,
            rules,
            color,
        ) in records:
            community, _ = Community.objects.get_or_create(
                slug=name.lower().replace(" ", "-"),
                defaults={
                    "name": name,
                    "description": description,
                    "creator": users[creator_index],
                    "is_featured": featured,
                    "member_limit": 250,
                    "category": categories[category_index],
                    "rules": rules,
                    "color": color,
                },
            )
            updated_fields = []
            if community.category_id != categories[category_index].id:
                community.category = categories[category_index]
                updated_fields.append("category")
            if community.rules != rules:
                community.rules = rules
                updated_fields.append("rules")
            if community.color != color:
                community.color = color
                updated_fields.append("color")
            if updated_fields:
                community.save(update_fields=updated_fields)
            communities.append(community)

        for community_index, community in enumerate(communities):
            for offset in range(5):
                user = users[(community_index + offset) % len(users)]
                role = "admin" if user == community.creator else "member"
                CommunityMember.objects.get_or_create(
                    community=community,
                    user=user,
                    defaults={"role": role},
                )
        return communities

    def seed_posts(self, users, communities):
        records = [
            (
                "Pairing up for the data structures midterm",
                "question",
                "I have started reviewing trees and graphs for next week's midterm. Would anyone like to meet twice this week and work through practice problems together?",
                ["data-structures", "study-group", "midterm"],
            ),
            (
                "A small project for the campus makers fair",
                "question",
                "Our team is prototyping a low-cost plant monitor with a microcontroller. We could use one more person comfortable with Python or basic soldering.",
                ["robotics", "python", "makerspace"],
            ),
            (
                "Compost pilot: volunteers wanted",
                "link",
                "The sustainability office is looking for students to help run a four-week compost pilot in the dining hall. Orientation is Thursday at 4 pm in the student union.",
                ["sustainability", "volunteering", "campus"],
            ),
            (
                "Tips for writing a clear lab report",
                "question",
                "I am finishing my first biology lab report and keep overexplaining the results section. What structure has helped you stay concise without leaving out important details?",
                ["biology", "lab-report", "writing"],
            ),
            (
                "Portfolio review afternoon next Wednesday",
                "question",
                "A few of us are meeting in the design studio to give each other kind, specific portfolio feedback. Bring one project you are comfortable discussing.",
                ["design", "portfolio", "feedback"],
            ),
            (
                "What helped you land your first internship?",
                "question",
                "I am preparing applications for summer roles and would love to hear what made the biggest difference for you: projects, referrals, interview practice, or something else?",
                ["internships", "career-advice", "interviews"],
            ),
            (
                "Friday board game night",
                "question",
                "We have the lounge booked from 6 to 9 pm this Friday. Bring a favorite game or just show up; we will have a few easy-to-learn options ready.",
                ["board-games", "meetup", "social"],
            ),
            (
                "A visual way to think about eigenvectors",
                "link",
                "I found a clear interactive explanation that helped the geometry click for me. What resources have made abstract linear algebra topics feel more intuitive?",
                ["physics", "mathematics", "study-resources"],
            ),
            (
                "Finding quieter places to study during finals",
                "question",
                "The library gets busy after lunch. Where have you found a reliable quiet spot with outlets, especially during exam week?",
                ["study-spots", "finals", "campus"],
            ),
            (
                "Photo walk: old campus and new buildings",
                "image",
                "A few of us are taking a relaxed photo walk on Saturday morning, starting by the clock tower. All cameras and experience levels welcome.",
                ["photography", "campus", "meetup"],
            ),
            (
                "Could our lab borrow a 3D printer?",
                "question",
                "We need a simple enclosure for a sensor project. Has anyone used the engineering lab printers, and do we need to book an induction first?",
                ["engineering", "3d-printing", "makerspace"],
            ),
            (
                "Share one change that made your commute easier",
                "question",
                "I am trying to make my bus-to-campus routine less rushed. Any advice on timing, bike parking, or good places to wait when it rains?",
                ["commuting", "transportation", "campus"],
            ),
        ]
        posts = []
        for index, (title, post_type, content, tags) in enumerate(records):
            community = communities[index % len(communities)]
            post, _ = Post.objects.get_or_create(
                slug=title.lower()
                .replace("?", "")
                .replace(":", "")
                .replace("'", "")
                .replace(" ", "-"),
                defaults={
                    "author": users[(index + 2) % len(users)],
                    "community": community,
                    "title": title,
                    "content": content,
                    "post_type": post_type,
                    "status": "published",
                    "tags": tags,
                },
            )
            if post.tags != tags:
                post.tags = tags
                post.save(update_fields=["tags"])
            posts.append(post)
        return posts

    def seed_comments(self, users, posts):
        records = [
            (
                0,
                0,
                None,
                "I am in. Tuesday afternoon in the library works for me; I can bring a set of graph problems.",
            ),
            (
                0,
                3,
                0,
                "Tuesday works. I will add a few tree traversal questions to the shared notes.",
            ),
            (
                1,
                1,
                None,
                "I can help with the sensor code. I used a similar board for my first-year design project.",
            ),
            (
                1,
                1,
                None,
                "The makerspace has spare jumper wires and a couple of compatible temperature sensors.",
            ),
            (
                2,
                6,
                None,
                "I signed up for the Thursday orientation. Happy to share the volunteer schedule here afterward.",
            ),
            (
                3,
                2,
                None,
                "A separate short paragraph for each result made my last report much easier to follow.",
            ),
            (
                3,
                5,
                5,
                "That is helpful. I will move the interpretation into the discussion and keep the results factual.",
            ),
            (
                4,
                3,
                None,
                "Would 2 pm work? I can bring a few printed project sheets and some sticky notes.",
            ),
            (
                5,
                4,
                None,
                "A small project with a clear README gave me something concrete to discuss in interviews.",
            ),
            (
                5,
                7,
                8,
                "Seconding this. I also practiced explaining tradeoffs out loud with a friend.",
            ),
            (
                6,
                5,
                None,
                "I can bring Azul and a cooperative game that takes about half an hour to learn.",
            ),
            (
                7,
                6,
                None,
                "The rotation demos from the course site were useful alongside the geometric explanation.",
            ),
            (
                8,
                7,
                None,
                "The second floor of the science building is usually quiet after 3 pm, and the tables have outlets.",
            ),
            (
                9,
                3,
                None,
                "Count me in. The courtyard looks great in the morning light this time of year.",
            ),
            (
                10,
                1,
                None,
                "You need a short safety induction; there are open slots posted on the engineering lab page.",
            ),
            (
                11,
                7,
                None,
                "I started taking the earlier bus and use the covered bike racks by the east entrance.",
            ),
        ]
        comments = []
        for post_index, user_index, parent_index, content in records:
            post = posts[post_index]
            parent = comments[parent_index] if parent_index is not None else None
            comment, _ = Comment.objects.get_or_create(
                post=post,
                author=users[user_index],
                content=content,
                defaults={"parent": parent},
            )
            comments.append(comment)

        for post_index in (0, 3, 5):
            accepted = Comment.objects.filter(
                post=posts[post_index], parent__isnull=True
            ).first()
            if accepted:
                accepted.accepted = True
                accepted.save(update_fields=["accepted"])
        return comments

    def seed_votes(self, users, posts, comments):
        for index, post in enumerate(posts):
            for offset in range(1, 4):
                voter = users[(index + offset) % len(users)]
                if voter != post.author:
                    post.upvote.add(voter)
            if index in (3, 7, 10):
                voter = users[(index + 5) % len(users)]
                if voter != post.author:
                    post.downvote.add(voter)

        for index, comment in enumerate(comments):
            voter = users[(index + 3) % len(users)]
            if voter != comment.author:
                comment.upvote.add(voter)
            if index in (5, 11):
                voter = users[(index + 6) % len(users)]
                if voter != comment.author:
                    comment.downvote.add(voter)
