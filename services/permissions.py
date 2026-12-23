"""FR-03: the four SRS roles and what each one may do.

Stored value  -> SRS role
Owner, Admin  -> Workspace Admin (Owner = the founder, cannot be changed)
Manager       -> Project Manager
Contributor   -> Contributor ("Member" is the pre-migration name)
Guest         -> Guest (read only)
"""
ADMIN_ROLES = ("Owner", "Admin")
MANAGER_ROLES = ("Owner", "Admin", "Manager")
WRITER_ROLES = MANAGER_ROLES + ("Contributor", "Member")
ASSIGNABLE_ROLES = ("Admin", "Manager", "Contributor", "Guest")

ROLE_LABELS = {
    "Owner": "Workspace Admin (Owner)", "Admin": "Workspace Admin",
    "Manager": "Project Manager", "Contributor": "Contributor",
    "Member": "Contributor", "Guest": "Guest",
}


def is_admin(role):
    return role in ADMIN_ROLES


def is_manager(role):
    return role in MANAGER_ROLES


def can_write(role):
    return role in WRITER_ROLES
