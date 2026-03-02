# Cloud Quiz System 🚀

A production-ready cloud-based quiz platform built with FastAPI and deployed on AWS EC2.

## 🔧 Tech Stack
- FastAPI
- JWT Authentication
- DynamoDB (AWS)
- Nginx Reverse Proxy
- Ubuntu EC2
- Systemd Service

## ⚙ Features
- User Registration & Login
- Token-based Authentication
- Create & Manage Quizzes
- Quiz Attempt & Score Calculation
- Leaderboard Ranking System
- Attempt History Tracking
- Interactive API Docs (/docs)

## 🏗 Architecture
User
 ↓
Nginx (Port 80)
 ↓
FastAPI (Port 8000 - internal)
 ↓
DynamoDB

## 🚀 Deployment
Hosted on AWS EC2 with production-ready configuration using:
- Nginx reverse proxy
- Background service (systemd)
- Cloud database (DynamoDB)
