import os
class Config:
 SECRET_KEY=os.getenv('SECRET_KEY','prasa-live-v5')
 SQLALCHEMY_DATABASE_URI=os.getenv('DATABASE_URL','sqlite:///prasa_sdms.db')
