from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime

db = SQLAlchemy()

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    location = db.Column(db.String(50), nullable=False)  # ward in Juja
    password_hash = db.Column(db.String(200), nullable=False)
    role = db.Column(db.String(20), nullable=False)      # resident, collector, business
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def workload_count(self):
        """Number of active (non-completed) requests assigned to this collector."""
        if self.role != 'collector':
            return 0
        return WasteRequest.query.filter_by(collector_id=self.id).filter(WasteRequest.status != 'completed').count()
    
    def __repr__(self):
        return f'<User {self.email}>'

class WasteRequest(db.Model):
    __tablename__ = 'waste_requests'
    
    id = db.Column(db.Integer, primary_key=True)
    resident_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    collector_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    waste_type = db.Column(db.String(50), nullable=False)
    location = db.Column(db.String(200), nullable=False)
    preferred_date = db.Column(db.DateTime, nullable=False)
    notes = db.Column(db.Text)
    status = db.Column(db.String(20), default='pending')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # New fields for on‑demand payment
    quantity = db.Column(db.Integer, nullable=False, default=1)
    amount = db.Column(db.Float, nullable=False, default=0.0)
    payment_status = db.Column(db.String(20), default='pending')  # pending, paid
    stkpush_id = db.Column(db.String(100), nullable=True)         # added for M-Pesa callback
    
    resident = db.relationship('User', foreign_keys=[resident_id], backref='requests')
    collector = db.relationship('User', foreign_keys=[collector_id], backref='assigned_requests')
    
    def __repr__(self):
        return f'<WasteRequest {self.id} - {self.status} - payment: {self.payment_status}>'

class Message(db.Model):
    __tablename__ = 'messages'
    
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    receiver_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    request_id = db.Column(db.Integer, db.ForeignKey('waste_requests.id'), nullable=True)
    message = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    sender = db.relationship('User', foreign_keys=[sender_id], backref='sent_messages')
    receiver = db.relationship('User', foreign_keys=[receiver_id], backref='received_messages')
    request = db.relationship('WasteRequest', backref='messages')
    
    def __repr__(self):
        return f'<Message {self.id} from {self.sender_id} to {self.receiver_id}>'

class Feedback(db.Model):
    __tablename__ = 'feedbacks'
    
    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey('waste_requests.id'), nullable=False, unique=True)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    request = db.relationship('WasteRequest', backref='feedback', uselist=False)
    
    def __repr__(self):
        return f'<Feedback {self.id} for request {self.request_id} - {self.rating} stars>'