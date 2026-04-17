# Django Consumer Boilerplate

This project is a minimal Django app that acts as a sample consumer for the chatbot service in the parent repository.

## Purpose

- Demonstrate how a Django application can call the chatbot API
- Provide a clean place to add end-to-end tests against a live or locally running chatbot service
- Make the integration contract explicit for the eventual host application

## Setup

Install the Django consumer dependencies:

```bash
cd consumer_django
python -m pip install -r requirements.txt
```

## Configuration

Environment variables:

- `CHATBOT_SERVICE_URL`
- `CHATBOT_API_KEY`
- `DJANGO_SECRET_KEY`

Defaults:

- `CHATBOT_SERVICE_URL=http://127.0.0.1:8000`
- `CHATBOT_API_KEY=replace-me`

## Run Tests

```bash
python manage.py test
```

## Run Locally

```bash
python manage.py migrate
python manage.py runserver
```
