def get_user_role(user):
    """Return the current database user's role, or None for an anonymous/inactive user."""
    if user.is_authenticated and user.is_active:
        return user.role
    return None
