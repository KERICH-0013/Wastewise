from app import app, db, User
from werkzeug.security import generate_password_hash

with app.app_context():
    admin = User.query.filter_by(email='admin@gmail.com').first()
    if admin:
        print(f"Admin exists: {admin.email}, role={admin.role}")
        # Ensure role is 'admin' and reset password
        admin.role = 'admin'
        admin.password_hash = generate_password_hash('Admin@123')
        db.session.commit()
        print("Admin role fixed and password reset to 'Admin@123'")
    else:
        admin = User(
            full_name='System Administrator',
            email='admin@gmail.com',
            phone='+254700000000',
            location='Juja',
            password_hash=generate_password_hash('Admin@123'),
            role='admin'
        )
        db.session.add(admin)
        db.session.commit()
        print("Admin created successfully!")

    # Verify
    admin_check = User.query.filter_by(email='admin@gmail.com').first()
    print(f"Final: {admin_check.email}, role={admin_check.role}")