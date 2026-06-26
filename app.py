from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from models import db, User, Product, CartItem, Order, OrderItem
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = 'change-this-secret'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///ecommerce.db'
app.config['UPLOAD_FOLDER'] = 'static/images'

db.init_app(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(uid):
    return User.query.get(int(uid))

# -------- HOME / PRODUCTS ----------
@app.route('/')
def index():
    q = request.args.get('q', '')
    if q:
        products = Product.query.filter(Product.name.contains(q)).all()
    else:
        products = Product.query.all()
    return render_template('index.html', products=products, q=q)

@app.route('/product/<int:pid>')
def product(pid):
    p = Product.query.get_or_404(pid)
    return render_template('product.html', p=p)

# -------- AUTH ----------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        if User.query.filter_by(email=request.form['email']).first():
            flash('Email already registered'); return redirect(url_for('register'))
        u = User(
            name=request.form['name'],
            email=request.form['email'],
            password=generate_password_hash(request.form['password'])
        )
        db.session.add(u); db.session.commit()
        flash('Registered! Please login.')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        u = User.query.filter_by(email=request.form['email']).first()
        if u and check_password_hash(u.password, request.form['password']):
            login_user(u)
            return redirect(url_for('admin_dashboard') if u.is_admin else url_for('index'))
        flash('Invalid credentials')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user(); return redirect(url_for('index'))

# -------- CART ----------
@app.route('/add_to_cart/<int:pid>')
@login_required
def add_to_cart(pid):
    item = CartItem.query.filter_by(user_id=current_user.id, product_id=pid).first()
    if item:
        item.quantity += 1
    else:
        db.session.add(CartItem(user_id=current_user.id, product_id=pid, quantity=1))
    db.session.commit()
    return redirect(url_for('cart'))

@app.route('/cart')
@login_required
def cart():
    items = CartItem.query.filter_by(user_id=current_user.id).all()
    total = sum(i.product.price * i.quantity for i in items)
    return render_template('cart.html', items=items, total=total)

@app.route('/remove_cart/<int:cid>')
@login_required
def remove_cart(cid):
    item = CartItem.query.get(cid)
    if item and item.user_id == current_user.id:
        db.session.delete(item); db.session.commit()
    return redirect(url_for('cart'))

# -------- CHECKOUT ----------
@app.route('/checkout', methods=['GET', 'POST'])
@login_required
def checkout():
    items = CartItem.query.filter_by(user_id=current_user.id).all()
    if not items:
        return redirect(url_for('index'))
    total = sum(i.product.price * i.quantity for i in items)
    if request.method == 'POST':
        order = Order(user_id=current_user.id, total=total)
        db.session.add(order); db.session.flush()
        for i in items:
            db.session.add(OrderItem(order_id=order.id, product_id=i.product_id,
                                     quantity=i.quantity, price=i.product.price))
            db.session.delete(i)
        db.session.commit()
        flash('Order placed successfully!')
        return redirect(url_for('orders'))
    return render_template('checkout.html', items=items, total=total)

@app.route('/orders')
@login_required
def orders():
    my_orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.created_at.desc()).all()
    return render_template('orders.html', orders=my_orders)

# -------- ADMIN ----------
@app.route('/admin')
@login_required
def admin_dashboard():
    if not current_user.is_admin: return redirect(url_for('index'))
    products = Product.query.all()
    return render_template('admin/dashboard.html', products=products)

@app.route('/admin/add', methods=['GET', 'POST'])
@login_required
def add_product():
    if not current_user.is_admin: return redirect(url_for('index'))
    if request.method == 'POST':
        file = request.files.get('image')
        filename = ''
        if file and file.filename:
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
            p = Product(
                name=request.form['name'],
                description=request.form['description'],
                price=float(request.form['price']),
                stock=int(request.form['stock']),
                category=request.form['category'],
                image=filename

            )
            db.session.add(p); db.session.commit()
        return redirect(url_for('admin_dashboard'))
    return render_template('admin/add_product.html')

@app.route('/admin/delete/<int:pid>')
@login_required
def delete_product(pid):
    if not current_user.is_admin: return redirect(url_for('index'))
    db.session.delete(Product.query.get(pid)); db.session.commit()
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/orders')
@login_required
def admin_orders():
    if not current_user.is_admin: return redirect(url_for('index'))
    all_orders = Order.query.order_by(Order.created_at.desc()).all()
    return render_template('admin/orders.html', orders=all_orders)

@app.route('/')
def home():
    products = Product.query.all()
    return render_template('index.html', products=products)

# -------- SETUP ----------
@app.cli.command('init-db')
def init_db():
    db.create_all()
    if not User.query.filter_by(email='admin@shop.com').first():
        db.session.add(User(name='Admin', email='admin@shop.com',
                            password=generate_password_hash('admin123'),
                            is_admin=True))
        db.session.commit()
    print('DB initialized. Admin login: admin@shop.com / admin123')

if __name__ == '__main__':
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    with app.app_context():
        db.create_all()
        # Auto-create admin user if not exists
        if not User.query.filter_by(email='admin@shop.com').first():
            admin = User(
                name='Admin',
                email='admin@shop.com',
                password=generate_password_hash('admin123'),
                is_admin=True
            )
            db.session.add(admin)
            db.session.commit()
            print('✅ Admin user created: admin@shop.com / admin123')
    app.run(debug=True)