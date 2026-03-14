from rest_framework import serializers
from django.contrib.auth.models import User
from .models import Category, Quiz, Question, QuizAttempt


# -------------------- USER SERIALIZERS --------------------

class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=True)

    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'password')

    def create(self, validated_data):
        return User.objects.create_user(
            username = validated_data['username'],
            email = validated_data.get('email', ''),
            password = validated_data['password']
        )


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField()


# -------------------- QUIZ SERIALIZERS --------------------

class QuestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Question
        fields = '__all__'


class QuizSerializer(serializers.ModelSerializer):
    questions = QuestionSerializer(many=True, read_only=True)

    class Meta:
        model = Quiz
        fields = '__all__'


class CategorySerializer(serializers.ModelSerializer):
    quizzes = QuizSerializer(many=True, read_only=True)

    class Meta:
        model = Category
        fields = '__all__'


# -------------------- QUIZ ATTEMPT + PROGRESS --------------------

class QuizAttemptSerializer(serializers.ModelSerializer):
    quiz_title = serializers.CharField(source="quiz.title", read_only=True)
    category = serializers.CharField(source="quiz.category.name", read_only=True)

    class Meta:
        model = QuizAttempt
        fields = (
            'id',
            'user',
            'quiz',
            'quiz_title',
            'category',
            'score',
            'total_questions',
            'correct_answers',
            'created_at',
        )
        read_only_fields = ('id', 'created_at', 'quiz_title', 'category')


# -------------------- DASHBOARD STATS SERIALIZER --------------------

class DashboardStatsSerializer(serializers.Serializer):
    total_quizzes = serializers.IntegerField()
    avg_score = serializers.FloatField()
    best_topic = serializers.CharField()
    weak_topic = serializers.CharField()
    accuracy = serializers.FloatField()
    attempts = QuizAttemptSerializer(many=True)
