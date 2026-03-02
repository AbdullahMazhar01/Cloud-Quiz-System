from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
import boto3
import uuid
from passlib.context import CryptContext
from jose import jwt, JWTError
from datetime import datetime, timedelta
from boto3.dynamodb.conditions import Attr
from typing import List
import datetime as dt

app = FastAPI(title="Cloud Quiz System API 🚀")

# ---------------- CORS ---------------- #

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------- SECURITY ---------------- #

SECRET_KEY = "supersecretkey"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()

# ---------------- DYNAMODB ---------------- #

dynamodb = boto3.resource("dynamodb", region_name="us-east-1")

users_table = dynamodb.Table("User")
quizzes_table = dynamodb.Table("Quizzes")
quiz_attempts_table = dynamodb.Table("QuizAttempts")

# ---------------- MODELS ---------------- #

class User(BaseModel):
    name: str
    email: EmailStr
    password: str

class Login(BaseModel):
    email: EmailStr
    password: str

class Quiz(BaseModel):
    title: str
    isPublic: bool = False

class Question(BaseModel):
    question: str
    options: list
    correct_answer: str

class AttemptAnswer(BaseModel):
    question: str
    selected_answer: str

class AttemptQuiz(BaseModel):
    answers: List[AttemptAnswer]

# ---------------- HELPERS ---------------- #

def hash_password(password: str):
    return pwd_context.hash(password)

def verify_password(plain, hashed):
    return pwd_context.verify(plain, hashed)

def create_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

# ---------------- HOME ---------------- #

@app.get("/")
def home():
    return {"message": "Cloud Quiz System Running 🚀"}

# ---------------- REGISTER ---------------- #

@app.post("/register")
def register(user: User):
    email = user.email.lower()

    response = users_table.scan(
        FilterExpression=Attr("email").eq(email)
    )

    if response["Items"]:
        raise HTTPException(status_code=400, detail="User already exists")

    users_table.put_item(
        Item={
            "userId": str(uuid.uuid4()),
            "name": user.name,
            "email": email,
            "password": hash_password(user.password)
        }
    )

    return {"message": "User registered successfully"}

# ---------------- LOGIN ---------------- #

@app.post("/login")
def login(user: Login):

    response = users_table.scan(
        FilterExpression=Attr("email").eq(user.email.lower())
    )

    if not response["Items"]:
        raise HTTPException(status_code=404, detail="User not found")

    db_user = response["Items"][0]

    if not verify_password(user.password, db_user["password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = create_token({"sub": user.email.lower()})

    return {
        "access_token": token,
        "token_type": "bearer"
    }

# ---------------- CREATE QUIZ ---------------- #

@app.post("/create-quiz")
def create_quiz(quiz: Quiz, user=Depends(verify_token)):

    quiz_id = str(uuid.uuid4())

    quizzes_table.put_item(
        Item={
            "quizId": quiz_id,
            "title": quiz.title,
            "createdBy": user["sub"],
            "questions": [],
            "isPublic": quiz.isPublic
        }
    )

    return {"quizId": quiz_id}

# ---------------- ADD QUESTION ---------------- #

@app.post("/add-question/{quiz_id}")
def add_question(quiz_id: str, question: Question, user=Depends(verify_token)):

    response = quizzes_table.get_item(Key={"quizId": quiz_id})

    if "Item" not in response:
        raise HTTPException(status_code=404, detail="Quiz not found")

    quiz = response["Item"]

    if quiz["createdBy"] != user["sub"]:
        raise HTTPException(status_code=403, detail="Not authorized")

    updated_questions = quiz.get("questions", [])

    updated_questions.append({
        "question": question.question,
        "options": question.options,
        "correct_answer": question.correct_answer
    })

    quizzes_table.update_item(
        Key={"quizId": quiz_id},
        UpdateExpression="SET questions = :q",
        ExpressionAttributeValues={":q": updated_questions}
    )

    return {"message": "Question added successfully"}

# ---------------- PUBLIC QUIZZES ---------------- #

@app.get("/public-quizzes")
def get_public_quizzes():

    response = quizzes_table.scan(
        FilterExpression=Attr("isPublic").eq(True)
    )

    return {"public_quizzes": response.get("Items", [])}

# ---------------- ATTEMPT QUIZ ---------------- #

@app.post("/attempt-quiz/{quiz_id}")
def attempt_quiz(quiz_id: str, attempt: AttemptQuiz, user=Depends(verify_token)):

    response = quizzes_table.get_item(Key={"quizId": quiz_id})

    if "Item" not in response:
        raise HTTPException(status_code=404, detail="Quiz not found")

    quiz = response["Item"]

    if not quiz.get("questions"):
        raise HTTPException(status_code=400, detail="Quiz has no questions")

    correct_answers = {
        q["question"]: q["correct_answer"]
        for q in quiz["questions"]
    }

    score = 0

    for ans in attempt.answers:
        if ans.question in correct_answers:
            if ans.selected_answer == correct_answers[ans.question]:
                score += 1

    total_questions = len(quiz["questions"])

    quiz_attempts_table.put_item(
        Item={
            "attemptId": str(uuid.uuid4()),
            "quizId": quiz_id,
            "userEmail": user["sub"],
            "score": score,
            "totalQuestions": total_questions,
            "timestamp": dt.datetime.utcnow().isoformat()
        }
    )

    return {
        "score": score,
        "total_questions": total_questions
    }

# ---------------- MY ATTEMPTS ---------------- #

@app.get("/my-attempts")
def get_my_attempts(user=Depends(verify_token)):

    response = quiz_attempts_table.scan(
        FilterExpression=Attr("userEmail").eq(user["sub"])
    )

    return {"attempts": response.get("Items", [])}

# ---------------- PROFESSIONAL LEADERBOARD ---------------- #

@app.get("/leaderboard/{quiz_id}")
def leaderboard(quiz_id: str):

    response = quiz_attempts_table.scan(
        FilterExpression=Attr("quizId").eq(quiz_id)
    )

    attempts = response.get("Items", [])

    if not attempts:
        raise HTTPException(status_code=404, detail="No attempts found")

    user_scores = {}

    for attempt in attempts:
        email = attempt["userEmail"]
        score = attempt["score"]

        if email not in user_scores:
            user_scores[email] = {
                "highest_score": score,
                "attempts": 1
            }
        else:
            user_scores[email]["attempts"] += 1

            if score > user_scores[email]["highest_score"]:
                user_scores[email]["highest_score"] = score

    leaderboard_list = []

    for email, data in user_scores.items():
        leaderboard_list.append({
            "email": email,
            "highest_score": data["highest_score"],
            "attempts": data["attempts"]
        })

    leaderboard_list = sorted(
        leaderboard_list,
        key=lambda x: x["highest_score"],
        reverse=True
    )

    for index, item in enumerate(leaderboard_list, start=1):
        item["rank"] = index

    return {
        "quiz_id": quiz_id,
        "leaderboard": leaderboard_list[:10]
    }
