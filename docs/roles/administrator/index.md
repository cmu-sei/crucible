# Infrastructure Administrator Guide

This guide helps infrastructure administrators, system operators, and technical staff deploy, operate, and maintain Crucible platforms.

## Overview

As an *Infrastructure Administrator*, you are responsible for the overall health, security, and reliability of the Crucible platform. This role is distinct from *Range Builders*, who create exercises, and *Instructors*, who deliver training. Your responsibilities focus on platform-wide operations rather than exercise content.

Key responsibilities include:

- Infrastructure planning and capacity management
- User account provisioning and permission management
- System monitoring, maintenance, and troubleshooting
- Security policy enforcement and compliance oversight
- Backup, recovery, and disaster preparedness
- Application-level configuration and integration management

## API Permissions

Each Crucible application maintains its own permission model. Infrastructure Administrators typically require an Administrator role within each application to manage users, roles, and system-level configuration.

Refer to the following documentation for application-specific permission details:

- [Alloy Permissions](https://github.com/cmu-sei/Alloy.Api/blob/development/docs/Permissions.md)
- [Player Permissions](https://github.com/cmu-sei/Player.Api/blob/main/docs/Permissions.md)
- [Caster Permissions](https://github.com/cmu-sei/Caster.Api/blob/development/docs/Permissions.md)
- [Steamfitter Permissions](https://github.com/cmu-sei/Steamfitter.Api/commit/d5515ce341b76bf4089639ecca7e87280d7f73df)
- [Blueprint Permissions](https://github.com/cmu-sei/Blueprint.Api/blob/main/Blueprint.Api/docs/Permissions.md)
- [Gallery Permissions](https://github.com/cmu-sei/Gallery.Api/blob/main/Gallery.Api/docs/Permissions.md)
- [CITE Permissions](https://github.com/cmu-sei/CITE.Api/blob/main/Cite.Api/docs/Permissions.md)

Blueprint, Gallery, and CITE each seed three system roles: **Administrator**, **Content Developer**, and **Observer**. **Administrator** holds every permission, and no one can edit it. Users with the `ManageRoles` permission can edit the other roles or add custom roles on the **Roles** page of the Administration View. By default, a user with the **Content Developer** role can create MSELs, scoring models, evaluations, collections, and exhibits, and manage the ones they create. Content Developers can also view every MSEL template and every CITE scoring model, but can't open other users' MSELs, evaluations, collections, or exhibits unless they're given access. Earlier releases gave this role access to other users' items. If you changed its permissions before upgrading, it keeps them, so check it on the **Roles** page. In Blueprint, adding only `UseAi` doesn't count as a change. Roles on a single MSEL, collection, exhibit, evaluation, scoring model, or team are separate from system roles. The creator of an item usually assigns those.

!!! note

    Each of these applications can also take system roles from your identity provider. A role name in the user's token that matches a role name in the application (ignoring case) applies that role. Keycloak realm roles work by default. See each application's permissions documentation above for the `ClaimsTransformation` settings.

## Platform Architecture

The following sections describe the core components and supporting services that make up the Crucible platform.

### Core Components

```text
Crucible Platform
├── Identity Management (Keycloak)
├── Container Orchestration (Kubernetes)
├── Application Services
│   ├── Player (User Interface)
│   ├── Caster (Infrastructure)
│   ├── Steamfitter (Scenarios)
│   ├── Alloy (Event Management)
│   ├── TopoMojo (Lab Creation)
│   ├── Gameboard (Competitions)
│   ├── Blueprint (MSEL)
│   ├── Gallery (Incident Data)
│   └── CITE (Threat Evaluation)
├── Supporting Services
│   ├── PostgreSQL (Database)
│   ├── Redis (Caching)
│   ├── File Storage (S3/MinIO)
│   └── Message Queue
└── Infrastructure
    ├── Load Balancers
    ├── SSL Termination
    ├── Monitoring Stack
    └── Logging Aggregation
```

## Related Resources

- [Range Builder Guide](../range-builder/index.md): Learn how to create and deploy exercises using Crucible components.
- [Instructor Guide](../instructor/index.md): Learn how instructors manage and deliver Crucible training.
- [Troubleshooting Playbook](troubleshooting/index.md): Learn how to diagnose and resolve common platform issues.
