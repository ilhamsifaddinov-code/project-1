from flask import Flask, render_template, request, redirect, url_for, flash, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
import os, qrcode, io, base64
import qrcode.image.svg

app = Flask(__name__)
app.config['SECRET_KEY'] = 'iron_body_responsive_2026'

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(BASE_DIR, 'iron_luxury.db')
app.config['UPLOAD_FOLDER'] = os.path.join(BASE_DIR, 'static', 'checks')

if not os.path.exists(app.config['UPLOAD_FOLDER']):
    os.makedirs(app.config['UPLOAD_FOLDER'])

csrf = CSRFProtect(app)
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.init_app(app)
login_manager.login_view = 'login'

# --- MODELLER ---
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(100), nullable=False)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(10), default='member')
    enrolls = db.relationship('Enrollment', backref='user_obj', lazy=True)
    orders = db.relationship('ProductOrder', backref='user_obj', lazy=True)

class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    price = db.Column(db.Integer)
    duration = db.Column(db.String(50))
    features = db.Column(db.Text)

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    price = db.Column(db.Integer)

class Enrollment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'))
    payment_status = db.Column(db.String(20), default='Tólenbegen')
    check_image = db.Column(db.String(200))
    end_date = db.Column(db.DateTime)
    course = db.relationship('Course')

class ProductOrder(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'))
    payment_status = db.Column(db.String(20), default='Tólenbegen')
    check_image = db.Column(db.String(200))
    product = db.relationship('Product')

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


@app.route('/')
def index():
    return render_template('index.html', courses=Course.query.all())

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user = User.query.filter_by(username=request.form['username']).first()
        if user and check_password_hash(user.password, request.form['password']):
            login_user(user)
            return redirect(url_for('admin' if user.role == 'admin' else 'profile'))
        flash("Login yamasa parol qáte!", "danger")
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        hashed = generate_password_hash(request.form['password'])
        new_u = User(full_name=request.form['full_name'], username=request.form['username'], password=hashed)
        try:
            db.session.add(new_u); db.session.commit()
            return redirect(url_for('login'))
        except: flash("Username bánt!", "danger")
    return render_template('register.html')

@app.route('/profile')
@login_required
def profile():
    verify_url = request.host_url + 'v/' + current_user.username
    factory = qrcode.image.svg.SvgPathImage
    qr_gen = qrcode.QRCode(version=1, box_size=5, border=1, image_factory=factory)
    qr_gen.add_data(verify_url)
    qr_gen.make(fit=True)
    img = qr_gen.make_image()
    
    buf = io.BytesIO()
    img.save(buf)
    svg_data = buf.getvalue().decode('utf-8')

    svg_data = svg_data.replace('fill="#000000"', 'fill="#D4AF37"')
    if '<svg ' in svg_data:
        svg_data = svg_data.replace('<svg ', '<svg style="background-color:black;" ')
        
    qr_b64 = base64.b64encode(svg_data.encode('utf-8')).decode('utf-8')
    return render_template('profile.html', enrolls=current_user.enrolls, orders=current_user.orders, qr_img=qr_b64)

@app.route('/v/<string:username>')
def verify_member(username):
    user = User.query.filter_by(username=username).first_or_404()
    sub = Enrollment.query.filter_by(user_id=user.id).order_by(Enrollment.id.desc()).first()
    return render_template('verify_member.html', member=user, sub=sub, now=datetime.now())

@app.route('/enroll/<int:course_id>', methods=['GET', 'POST'])
@login_required
def enroll(course_id):
    course = db.session.get(Course, course_id)
    if request.method == 'POST':
        enr = Enrollment(user_id=current_user.id, course_id=course_id, end_date=datetime.utcnow()+timedelta(days=30))
        db.session.add(enr); db.session.commit(); return redirect(url_for('profile'))
    return render_template('enroll.html', course=course)

@app.route('/buy/<int:course_id>')
@login_required
def buy(course_id):
    enr = Enrollment(user_id=current_user.id, course_id=course_id, end_date=datetime.utcnow()+timedelta(days=30))
    db.session.add(enr); db.session.commit(); return redirect(url_for('profile'))

@app.route('/payment/<int:enr_id>', methods=['GET', 'POST'])
@login_required
def payment(enr_id):
    enr = db.session.get(Enrollment, enr_id)
    if request.method == 'POST':
        file = request.files.get('check_file')
        if file:
            filename = secure_filename(f"gym_{enr.id}_{int(datetime.now().timestamp())}.png")
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            enr.check_image = filename
            enr.payment_status = 'Tekserilmekte'
            db.session.commit(); return redirect(url_for('profile'))
    return render_template('payment.html', enr=enr)

@app.route('/shop')
def shop():
    return render_template('shop.html', products=Product.query.all())

@app.route('/order_product/<int:product_id>')
@login_required
def order_product(product_id):
    order = ProductOrder(user_id=current_user.id, product_id=product_id)
    db.session.add(order); db.session.commit(); return redirect(url_for('profile'))

@app.route('/pay_order/<int:order_id>', methods=['GET', 'POST'])
@login_required
def pay_order(order_id):
    order = db.session.get(ProductOrder, order_id)
    if request.method == 'POST':
        file = request.files.get('check_file')
        if file:
            filename = secure_filename(f"prod_{order.id}.png")
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            order.check_image = filename
            order.payment_status = 'Tekserilmekte'
            db.session.commit(); return redirect(url_for('profile'))
    return render_template('payment_product.html', order=order)

@app.route('/admin')
@login_required
def admin():
    if current_user.role != 'admin': abort(403)
    return render_template('admin.html', enrolls=Enrollment.query.all(), orders=ProductOrder.query.all())

@app.route('/admin/confirm_gym/<int:id>')
@login_required
def confirm_gym(id):
    enr = db.session.get(Enrollment, id); enr.payment_status = 'Tólendi'; db.session.commit(); return redirect(url_for('admin'))

@app.route('/admin/confirm_prod/<int:id>')
@login_required
def confirm_prod(id):
    order = db.session.get(ProductOrder, id); order.payment_status = 'Tólendi'; db.session.commit(); return redirect(url_for('admin'))

@app.route('/logout')
def logout():
    logout_user(); return redirect(url_for('index'))

def seed():
    if not Course.query.first():
        db.session.add_all([
            Course(title="STANDART", price=200000, duration="1 ay", features="Zalǵa kiriw,Dush,Individual Shkaf"),
            Course(title="PREMIUM", price=550000, duration="3 ay", features="Zal,Sauna,Jeke Trener,Individual Shkaf"),
            Course(title="VIP", price=1800000, duration="1 jıl", features="24/7 Kiriw,Basseyin,Jeke Trener,Nutritionist")
        ])
    if not Product.query.first():
        db.session.add_all([Product(name="Whey Protein", price=450000), Product(name="Creatine", price=180000)])
    if not User.query.filter_by(username='admin').first():
        db.session.add(User(full_name="Sistema Basqarıwshısı", username="admin", password=generate_password_hash("admin777"), role="admin"))
    db.session.commit()

if __name__ == '__main__':
    with app.app_context():
        db.create_all(); seed()
    app.run(host='0.0.0.0', port=3000, debug=True)