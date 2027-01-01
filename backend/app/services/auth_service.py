from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.auth import create_access_token, hash_password, verify_password
from app.models import Cart, User, UserProfile


class EmailAlreadyRegistered(Exception):
    pass


class RegistrationUnavailable(Exception):
    pass


class InvalidCredentials(Exception):
    pass


def register_user(
    db,
    *,
    email,
    password,
    full_name,
    phone_number,
    delivery_address,
    city,
    dietary_preference,
    allergens,
    default_order_budget,
):
    try:
        if db.query(User).filter(User.email == email).first():
            raise EmailAlreadyRegistered

        user = User(email=email, password_hash=hash_password(password))
        user.profile = UserProfile(
            full_name=full_name,
            phone_number=phone_number,
            delivery_address=delivery_address,
            city=city,
            dietary_preference=dietary_preference,
            allergens=allergens,
            default_order_budget=default_order_budget,
        )
        user.cart = Cart()
        db.add(user)
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise EmailAlreadyRegistered from None
    except SQLAlchemyError:
        db.rollback()
        raise RegistrationUnavailable from None

    return user, create_access_token(user.id)


def login_user(db, *, email, password):
    user = db.query(User).filter(User.email == email).first()
    if user is None or not verify_password(password, user.password_hash):
        raise InvalidCredentials
    return user, create_access_token(user.id)
