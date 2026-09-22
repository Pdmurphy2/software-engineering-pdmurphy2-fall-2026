// Mirrors backend/app/api/auth_schemas.py.

/** A signed-in user's public identity -- never includes the password hash. */
export interface UserOut {
  id: string;
  email: string;
}
