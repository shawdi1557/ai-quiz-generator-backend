from django.db import models
from django.contrib.auth.models import User
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response

from django.contrib.auth import authenticate
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Quiz, Question, QuizAttempt, Category
from .serializers import RegisterSerializer, LoginSerializer, QuizAttemptSerializer

import google.generativeai as genai
from django.conf import settings
import json, re

genai.configure(api_key=settings.GENAI_API_KEY)


# -------------------------------------------------------------------
# NORMALIZE CORRECT ANSWERS (MAIN FIX)
# -------------------------------------------------------------------
def normalize_answer(ans):
    if not ans:
        return "A"

    ans = str(ans).strip().upper()

    # Allow formats:
    # "A", "a", "A.", "OPTION A", "A) print()", "A - example"
    if ans.startswith("A"):
        return "A"
    if ans.startswith("B"):
        return "B"
    if ans.startswith("C"):
        return "C"
    if ans.startswith("D"):
        return "D"

    # fallback default
    return "A"


# -------------------------------------------------------------------
# USER REGISTER
# -------------------------------------------------------------------
@api_view(["POST"])
@permission_classes([AllowAny])
def register_user(request):
    serializer = RegisterSerializer(data=request.data)
    if serializer.is_valid():
        user = serializer.save()
        refresh = RefreshToken.for_user(user)

        return Response({
            "message": "User registered successfully",
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
            },
            "refresh": str(refresh),
            "access": str(refresh.access_token),
        })
    return Response(serializer.errors, status=400)


# -------------------------------------------------------------------
# USER LOGIN
# -------------------------------------------------------------------
@api_view(["POST"])
@permission_classes([AllowAny])
def login_user(request):
    serializer = LoginSerializer(data=request.data)

    if serializer.is_valid():
        username = serializer.validated_data["username"]
        password = serializer.validated_data["password"]

        user = authenticate(username=username, password=password)
        if user:
            refresh = RefreshToken.for_user(user)
            return Response({
                "message": "Login successful",
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "username": user.username,
                "user_id": user.id,
            })

        return Response({"error": "Invalid username or password"}, status=401)

    return Response(serializer.errors, status=400)


# -------------------------------------------------------------------
# GENERATE QUIZ
# -------------------------------------------------------------------
@api_view(["POST"])
def generate_quiz(request):
    topic = request.data.get("topic")
    difficulty = request.data.get("difficulty", "easy")
    num_questions = int(request.data.get("num_questions", 5))

    if not topic:
        return Response({"error": "Please provide a topic"}, status=400)

    category, _ = Category.objects.get_or_create(name=topic)

    # GEMINI prompt
    prompt = (
        f"Generate {num_questions} multiple-choice questions about {topic}. "
        f"Difficulty: {difficulty}. Return ONLY pure JSON array with keys: "
        f"question, option_a, option_b, option_c, option_d, correct_answer (A/B/C/D)."
    )

    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        gen_response = model.generate_content(prompt)

        raw = gen_response.text.strip()
        raw = re.sub(r"```json|```", "", raw).strip()

        if not raw.startswith("["):
            s = raw.find("[")
            e = raw.rfind("]")
            if s != -1 and e != -1:
                raw = raw[s:e + 1]

        questions_json = json.loads(raw)

    except Exception as e:
        return Response({"error": f"AI Generation Error: {str(e)}"}, status=500)

    # Create Quiz
    quiz = Quiz.objects.create(
        title=f"{topic} Quiz",
        description=f"Auto quiz on {topic}",
        category=category,
        difficulty=difficulty,
    )

    formatted = []
    for q in questions_json:
        correct = normalize_answer(q.get("correct_answer"))  # FIXED

        q_obj = Question.objects.create(
            quiz=quiz,
            question_text=q.get("question"),
            option_a=q.get("option_a"),
            option_b=q.get("option_b"),
            option_c=q.get("option_c"),
            option_d=q.get("option_d"),
            correct_answer=correct,
        )

        formatted.append({
            "id": q_obj.id,
            "question": q_obj.question_text,
            "options": [
                q_obj.option_a,
                q_obj.option_b,
                q_obj.option_c,
                q_obj.option_d,
            ],
        })

    return Response({
        "message": "Quiz generated successfully",
        "quiz_id": quiz.id,
        "questions": formatted,
    })


# -------------------------------------------------------------------
# SUBMIT QUIZ
# -------------------------------------------------------------------
@api_view(["POST"])
def submit_quiz(request, quiz_id):
    answers = request.data.get("answers", {})

    try:
        quiz = Quiz.objects.get(id=quiz_id)
    except Quiz.DoesNotExist:
        return Response({"error": "Quiz not found"}, status=404)

    score = 0
    correct_count = 0
    correct_map = {}

    for q_id, selected in answers.items():
        try:
            q = Question.objects.get(id=q_id)
        except:
            continue

        correct_dict = {
            "A": q.option_a,
            "B": q.option_b,
            "C": q.option_c,
            "D": q.option_d,
        }

        correct_option = correct_dict[q.correct_answer]
        correct_map[q.id] = correct_option

        if selected == correct_option:
            score += 1
            correct_count += 1

    attempt = QuizAttempt.objects.create(
        user=request.user if request.user.is_authenticated else None,
        quiz=quiz,
        score=score,
        total_questions=len(answers),
        correct_answers=correct_count,
    )

    return Response({
        "message": "Quiz submitted successfully",
        "quiz_title": quiz.title,
        "score": score,
        "correct_answers": correct_count,
        "total_questions": len(answers),
        "attempt_id": attempt.id,
        "correct_answers_map": correct_map,
    })


# -------------------------------------------------------------------
# PROGRESS DASHBOARD (JWT REQUIRED)
# -------------------------------------------------------------------
# -----------------------------------------------------------
#  USER DASHBOARD STATS (JWT Protected + GET Allowed)
# -----------------------------------------------------------
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def dashboard_stats(request):
    user = request.user
    attempts = QuizAttempt.objects.filter(user=user).order_by("-created_at")

    total = attempts.count()

    if total == 0:
        return Response({
            "total_attempts": 0,
            "avg_score": 0,
            "attempts": [],
            "topic_strength": []
        })

    # Average score
    avg_score = sum(a.score for a in attempts) / total

    # Topic strength stats
    topic_data = {}
    for att in attempts:
        topic = att.quiz.category.name
        if topic not in topic_data:
            topic_data[topic] = {"total": 0, "correct": 0}

        topic_data[topic]["total"] += att.total_questions
        topic_data[topic]["correct"] += att.correct_answers

    topic_strength = []
    for topic, v in topic_data.items():
        topic_strength.append({
            "topic": topic,
            "avg_score": round(v["correct"] / v["total"] * 5, 2),  # 0–5 scaling
            "attempts": v["total"]
        })

    # Serialize attempts
    serialized = []
    for a in attempts:
        serialized.append({
            "id": a.id,
            "quiz_title": a.quiz.title,
            "score": a.score,
            "total_questions": a.total_questions,
            "created_at": a.created_at
        })

    return Response({
        "total_attempts": total,
        "avg_score": round(avg_score, 2),
        "topic_strength": topic_strength,
        "attempts": serialized
    })
