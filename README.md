# CampusHub Backend

Backend API for **CampusHub**, a university-focused social platform where students can create communities, ask questions, share knowledge, discuss courses, discover campus events, and help each other.

The backend is built with **Django + Django REST Framework** and is designed to communicate with a **Next.js frontend**.

---

## 🚀 Tech Stack

| Technology | Purpose |
|---|---|
| Python | Backend programming language |
| Django | Web framework |
| Django REST Framework | REST API |
| PostgreSQL | Primary database |
| Redis | Caching and real-time infrastructure |
| Django Channels | WebSockets / real-time features |
| Simple JWT | Authentication |
| Pillow | Image processing |
| django-filter | API filtering |
| drf-spectacular | OpenAPI / Swagger documentation |
| Docker | Development and deployment |

---

## 📁 Project Structure

```text
backend/
│
├── config/
│   ├── settings/
│   │   ├── base.py
│   │   ├── development.py
│   │   └── production.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
│
├── apps/
│   ├── accounts/
│   ├── universities/
│   ├── communities/
│   ├── posts/
│   ├── comments/
│   ├── votes/
│   ├── notifications/
│   ├── moderation/
│   ├── courses/
│   ├── events/
│   ├── messaging/
│   └── search/
│
├── manage.py
├── requirements.txt
├── .env.example
└── README.md
```

---

## ✨ Main Features

### Authentication

- Student registration
- Login and logout
- JWT authentication
- Token refresh
- Email verification
- Password reset
- Protected API endpoints

### Universities

- University profiles
- Student-university relationships
- University email verification
- University-specific content

### Communities

- Create communities
- Join and leave communities
- Community members
- Community moderators
- Community rules
- Community-specific posts

### Posts

Students can create:

- Text posts
- Image posts
- Link posts
- Questions
- Polls

Students can also:

- Edit posts
- Delete posts
- Save posts
- Report posts

### Comments

- Create comments
- Edit comments
- Delete comments
- Nested replies
- Comment voting
- Accepted answers

### Voting

- Upvotes
- Downvotes
- Vote removal
- Post scores
- Comment scores

### Feed & Discovery

- Personalized feed
- Popular posts
- New posts
- Search
- Community discovery

### Notifications

Notifications for:

- Post replies
- Comment replies
- Mentions
- Upvotes
- Follows
- Community activity

### Moderation

- Report posts
- Report comments
- Report users
- Moderator dashboard
- Remove content
- Community bans
- User suspension

### Courses

- University courses
- Course discussions
- Course resources
- Academic communities

### Events

- Campus events
- Event creation
- Event details
- Event attendance

### Messaging

- Direct messages
- Conversations
- WebSocket communication
- Real-time notifications
- Online presence

---

# 🛠️ Getting Started

## Prerequisites

Make sure you have installed:

- Python 3.12+
- PostgreSQL
- Redis
- Git

Docker is recommended for local development.

---

## 1. Clone the repository

```bash
git clone <repository-url>
cd backend
```

---

## 2. Create a virtual environment

### Windows

```bash
python -m venv venv
venv\Scripts\activate
```

### Linux / macOS

```bash
python3 -m venv venv
source venv/bin/activate
```

---

## 3. Install dependencies

```bash
pip install -r requirements.txt
```

---

# 🔐 Environment Variables

Create a `.env` file in the backend root directory.

Example:

```env
DEBUG=True
SECRET_KEY=generate-a-unique-random-secret
ALLOWED_HOSTS=localhost,127.0.0.1
POSTGRES_DB=campushub
POSTGRES_USER=campushub
POSTGRES_PASSWORD=campushub_local_dev
DATABASE_URL=postgresql://campushub:campushub_local_dev@localhost:5432/campushub
REDIS_URL=redis://localhost:6379/0
CORS_ALLOWED_ORIGINS=http://localhost:3000
CSRF_TRUSTED_ORIGINS=http://localhost:3000
EMAIL_PORT=587
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
EMAIL_USE_TLS=True
```

For Docker Compose, the backend automatically uses the `db` and `redis` service
hosts instead of `localhost`. Replace the development secret and database
password before deploying; production settings also require `ALLOWED_HOSTS`,
`CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, and `DEFAULT_FROM_EMAIL`.

### Important

Never commit `.env` to Git.

Add it to `.gitignore`:

```gitignore
.env
```

Use `.env.example` to document required variables without exposing secrets.

---

# 🗄️ Database Setup

Create the PostgreSQL database:

```sql
CREATE DATABASE campushub;
```

Run migrations:

```bash
python manage.py migrate
```

Create an administrator:

```bash
python manage.py createsuperuser
```

---

# ▶️ Running the Development Server

Start Django:

```bash
python manage.py runserver
```

The API will be available at:

```text
http://127.0.0.1:8000/
```

Django Admin:

```text
http://127.0.0.1:8000/admin/
```

---

# 🔑 Authentication

CampusHub uses JWT authentication.

Typical authentication flow:

```text
Register
   ↓
Email verification
   ↓
Login
   ↓
Access token
   ↓
Authenticated API requests
```

Example login request:

```http
POST /api/v1/auth/login/
Content-Type: application/json
```

```json
{
  "email": "student@example.com",
  "password": "password"
}
```

Authenticated requests use:

```http
Authorization: Bearer <access-token>
```

---

# 🌐 API Structure

All API endpoints are versioned.

Base path:

```text
/api/v1/
```

Main API areas:

```text
/api/v1/auth/
/api/v1/users/
/api/v1/universities/
/api/v1/communities/
/api/v1/posts/
/api/v1/comments/
/api/v1/votes/
/api/v1/notifications/
/api/v1/moderation/
/api/v1/courses/
/api/v1/events/
/api/v1/messages/
```

---

# 📚 API Documentation

The project uses `drf-spectacular` for OpenAPI documentation.

Recommended development endpoints:

```text
/api/docs/
/api/schema/
```

The exact URLs can be configured in Django's URL configuration.

---

# 🔌 Next.js Integration

The backend is designed to serve a separate Next.js frontend.

```text
Next.js
http://localhost:3000
       │
       │ HTTP / REST
       ▼
Django API
http://localhost:8000
```

Configure CORS to allow the frontend origin:

```env
CORS_ALLOWED_ORIGINS=http://localhost:3000
```

---

# ⚡ Real-Time Architecture

CampusHub will use Django Channels for real-time functionality.

```text
Next.js
   │
   │ WebSocket
   ▼
Django Channels
   │
   ▼
Redis
```

Real-time functionality includes:

- Direct messaging
- Notifications
- Online status
- Read receipts

Normal CRUD operations should continue using REST APIs.

---

# 🧪 Testing

Run the Django test suite:

```bash
python manage.py test
```

Tests should cover:

- Models
- Serializers
- API endpoints
- Authentication
- Permissions
- Community membership
- Posts
- Comments
- Voting
- Moderation

Recommended structure:

```text
tests/
├── test_models.py
├── test_api.py
└── test_permissions.py
```

---

# 🐳 Docker

Docker will be used to provide a consistent development environment.

Expected services:

```text
backend
frontend
postgres
redis
```

Start the development environment:

```bash
docker compose up --build
```

Stop the services:

```bash
docker compose down
```

---

# 🔒 Security

The backend should follow these principles:

- Never commit secrets.
- Use Django's password hashing.
- Validate all incoming data.
- Use permission classes for protected resources.
- Validate uploaded files.
- Limit upload sizes.
- Use HTTPS in production.
- Set `DEBUG=False` in production.
- Configure CORS explicitly.
- Use secure production environment variables.
- Prevent unauthorized object modification.
- Prevent duplicate votes.
- Rate-limit sensitive endpoints.

---

# 🧩 Django Applications

## `accounts`

Responsible for:

- Users
- Authentication
- Profiles
- Email verification
- Password management

## `universities`

Responsible for:

- Universities
- University verification
- Student-university relationships

## `communities`

Responsible for:

- Communities
- Membership
- Moderators
- Community rules

## `posts`

Responsible for:

- Posts
- Post types
- Post media
- Saved posts

## `comments`

Responsible for:

- Comments
- Nested replies
- Accepted answers

## `votes`

Responsible for:

- Upvotes
- Downvotes
- Vote management

## `notifications`

Responsible for:

- User notifications
- Notification types
- Notification status

## `moderation`

Responsible for:

- Reports
- Bans
- Content moderation

## `courses`

Responsible for:

- Courses
- Course discussions
- Course resources

## `events`

Responsible for:

- Campus events
- Event attendance

## `messaging`

Responsible for:

- Conversations
- Messages
- WebSockets

## `search`

Responsible for:

- Post search
- Community search
- User search
- Course search

---

# 🗺️ Development Roadmap

```text
Foundation
    ↓
Authentication
    ↓
Universities
    ↓
Communities
    ↓
Posts
    ↓
Comments & Voting
    ↓
Feed & Search
    ↓
Profiles & Social
    ↓
Notifications
    ↓
Moderation
    ↓
Courses
    ↓
Events
    ↓
Messaging
    ↓
Admin
    ↓
Production
```

---

# 🎯 MVP

The first release focuses on:

- Authentication
- University selection
- Student profiles
- Communities
- Community membership
- Posts
- Comments
- Voting
- Home feed
- Search
- Saved posts

The core MVP journey is:

```text
Register
   ↓
Verify email
   ↓
Select university
   ↓
Join community
   ↓
Create post
   ↓
Receive comments
   ↓
Vote
   ↓
Discover more content
```

---

# 🤝 Contributing

1. Create a feature branch:

```bash
git checkout -b feature/community-system
```

2. Make your changes.

3. Run tests:

```bash
python manage.py test
```

4. Check formatting and linting.

5. Commit your changes:

```bash
git commit -m "feat: add community system"
```

6. Push the branch:

```bash
git push origin feature/community-system
```

7. Open a pull request.

---

# 📌 Development Principles

### Keep the backend modular

Each Django application should have one clear responsibility.

### Keep APIs predictable

Use consistent URL naming, HTTP methods, response formats, and error handling.

### Validate at the API boundary

Never assume frontend validation is sufficient.

### Protect every resource

Authentication alone is not enough. Use permissions and object-level authorization.

### Build incrementally

Do not implement advanced features before the core product is stable.

---

# 📄 License

License information will be added when the project license is finalized.

---

## CampusHub

**A community platform built for university students.**

> Ask. Share. Learn. Connect.