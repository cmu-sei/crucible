# ![Blueprint Logo](../assets/blueprint-logo.png) Blueprint: Building a MSEL

## Overview

[**Blueprint**](#glossary) is a web app that helps users create a [Master Scenario Event List (MSEL)](#glossary) and [events](#glossary) more easily. It lets users choose and define simulated entities, attacks, time frames, and regulators affected by the scenario. Users can view, edit, create, and approve events in the MSEL using Blueprint.

Blueprint makes it easier to build and view the MSEL compared to using an Excel spreadsheet. It also helps teams collaborate, even if they are from different teams. Blueprint can connect with Player, Gallery, CITE, and Caster to help automate exercise setup, and runs the MSEL's [automation tasks](#automation-tasks) during the exercise.

For installation, refer to these GitHub repositories.

- [Blueprint UI Repository](https://github.com/cmu-sei/Blueprint.Ui)
- [Blueprint API Repository](https://github.com/cmu-sei/Blueprint.Api)

## Configuration

Configure and deploy Blueprint using the [Blueprint Helm Chart](https://github.com/cmu-sei/helm-charts/tree/main/charts/blueprint). The Helm Chart README provides detailed instructions for all deployment settings.

### Classification Banner

Blueprint UI supports an optional, customizable classification banner that displays persistently at the top of the application. The banner can show classification labels (such as "UNCLASSIFIED" or "SECRET"), maintenance messages, or any other persistent notification. Configure the banner through `HeaderBarSettings` in the Helm chart. See the [Classification Banner](https://github.com/cmu-sei/helm-charts/tree/main/charts/blueprint#classification-banner) section of the Blueprint Helm Chart README for configuration details.

## Permissions and Roles

Blueprint grants access at two levels: a *system role* that applies to every MSEL, and a *MSEL role* that applies to one MSEL.

Blueprint comes with these system roles:

- **Administrator:** Can perform every action, including managing users, roles, groups, and the shared templates in the Administration View.
- **Content Developer:** Can create MSELs, and view, edit, and push integrations for any MSEL.
- **Observer:** Can view every MSEL, but can't change anything.

An administrator can add more system roles. Most people who build MSELs hold the Content Developer role, or no system role and a MSEL role on the MSELs they work on.

MSEL roles (**Owner**, **Editor**, **Approver**, **Move Editor**, **Facilitator**, **Evaluator**, and **Viewer**) give access to a single MSEL. The MSEL's owner, or a user with the Content Developer or Administrator system role, assigns them on the **Contributors** tab. See [Contributors](#contributors) for what each one can do.

A user on one of the MSEL's teams with no MSEL role is a participant, and sees the [Exercise View](#exercise-view) once the MSEL is pushed, and the [Tasks page](#tasks-page) when it is added to Player as an app.

Refer to the [Administrator Guide](#administrator-guide) for more information on additional administrative actions.

## Administrator Guide

Blueprint administrators use the Administration View to manage users and units, and to configure organization, Gallery card, CITE action, CITE role, and Player application templates for content developers building MSELs.

### Administration View

Across the Crucible exercise applications, the **Administration View** is where privileged users configure the platform and control access. It includes user and team management, role and permission assignment, and setup and maintenance of app-specific templates and content. The Administration View is where admins prepare and manage the environment so events run smoothly for participants.

Accessing the Administration View is the same in all Crucible exercise applications: expand the dropdown next to your username in the top-right corner and select **Administration**.

![The Administration dropdown in the top right-corner](img/crucible-administration.png)

#### Units

The Units page lists all the units in Blueprint. A unit is an organizational entity, such as a team, department, or agency, that groups users for exercise purposes. Administrators can add, edit, and delete units, and assign users to their respective units.

![Blueprint Units administration page showing several units with edit and delete icons](img/bp-admin-units-page.png)

##### Add a Unit

1. Expand the dropdown next to your username in the top-right corner and select **Administration**.
2. Under **Units**, click **+** (**Add Unit**).
3. In **Name**, enter the unit name (for example, `Carnegie Mellon University`).
4. In **Short Name**, enter a short name or acronym (for example, `CMU`).
5. Click **Save**.

##### Edit, Delete, and Search for a Unit

- **Edit:** Click **Edit** (pencil icon) next to the unit, make the desired changes, and click **Save**.
- **Delete:** Click **Delete** (trash can icon) next to the unit.
- **Search:** In the **Search** field, enter the name of the unit.

##### Add/Remove Users from a Unit

To add a user to a unit:

1. Click the unit row to expand its configuration.
2. Under **All Users**, find the user and click **Add User**.

To remove a user from a unit, under **Unit Users**, find the user and click **Remove**.

![Blueprint Units page with unit expanded showing Users and Unit Members panels](img/bp-add-remove-users.png)

#### Data Fields

The Data Fields page lists all data field templates available for use in MSEL scenario events. Data fields define the columns that appear on a MSEL - similar to column headers in a spreadsheet. The **Info** and **Facil** checkboxes control whether the field displays for information events and facilitation events, respectively. Content developers can pull these templates into a MSEL from the **Data Fields** tab.

##### Add a Data Field Template

1. Under **Data Fields**, click **+** (**Add a template data field**).
2. In **Name**, enter the field name (for example, `Delivery Method`).
3. In **Data Type**, select the data type. Available types: Attack Technique, Boolean, Card, Checkbox, Competency, `DateTime`, Defensive Technique, Double, `Html`, Integer, IpAddress, Move, Network, Organization, SourceType, Status, String, Team, TeamsMultiple, Url, User. The **Attack Technique** and **Defensive Technique** types offer a MSEL's [technique pools](#techniques). See [Data Value Checks](#data-value-checks) for the values IpAddress, Network, and `DateTime` fields accept.
4. Check **Use Option List** to provide a predefined list of selectable values for the field (for example, `Low, Medium, High`).
5. Click **Save**.

##### Edit, Delete, and Search for a Data Field Template

- **Edit:** Click **Edit** (pencil icon) next to the field, make the desired changes, and click **Save**.
- **Delete:** Click **Delete** (trash can icon) next to the field.
- **Search:** In the **Search** field, enter the name of the data field template.

#### Inject Types

The Inject Types page lists all inject type templates available for use in MSELs. An inject type defines the structure and data fields for a category of scenario events.

##### Add an Inject Type

1. Under **Inject Types**, click **+** (**Add Inject Type**).
2. In **Name**, enter the inject type name (for example, `Email`).
3. In **Description**, enter a brief description (for example, `Email-based scenario events`).
4. Click **Save**.

##### Edit, Delete, and Search for an Inject Type

- **Edit:** Click **Edit** (pencil icon) next to the inject type, make the desired changes, and click **Save**.
- **Delete:** Click **Delete** (trash can icon) next to the inject type.
- **Search:** In the **Search** field, enter the name of the inject type.

#### Catalogs

The Catalogs page lists all catalog templates available for use in MSELs. A catalog is a reusable collection of scenario events associated with a specific inject type.

##### Add a Catalog

1. Under **Catalogs**, click **+** (**Add Catalog**).
2. In **Name**, enter the catalog name.
3. In **Description**, enter a brief description.
4. In **Inject Type**, select the inject type for this catalog.
5. Check **Is a Public Catalog** to make the catalog available to all users.
6. Under **Data Fields to Show on Inject List**, check the fields to display.
7. Click **Save**.

##### Edit, Delete, and Search for a Catalog

- **Edit:** Click **Edit** (pencil icon) next to the catalog, make the desired changes, and click **Save**.
- **Delete:** Click **Delete** (trash can icon) next to the catalog.
- **Search:** In the **Search** field, enter the name of the catalog.

#### Organizations

The Organizations page lists all organization templates available for use in MSELs. An organization template defines a reusable entity  -  such as a government agency, company, or media outlet  -  that can be added to MSEL events. Content developers can pull these templates into a MSEL from the **Organizations** tab.

##### Add an Organization Template

1. Under **Organizations**, click **+** (**Add Organization Template**).
2. In **Long Name**, enter the full organization name (for example, `Cybersecurity and Infrastructure Security Agency`).
3. In **Short Name**, enter a short name or acronym (for example, `CISA`).
4. In **Summary**, enter a brief description (for example, `Security agency`).
5. In **Email**, enter the organization's email address (for example, `john@cisa.gov`).
6. In **Description**, enter the full organization description.
7. Click **Save**.

##### Edit, Delete, and Search for an Organization Template

- **Edit:** Click **Edit** (pencil icon) next to the organization template, make the desired changes, and click **Save**.
- **Delete:** Click **Delete** (trash can icon) next to the organization template.
- **Search:** In the **Search** field, enter the name of the organization template.

#### Gallery Cards

The Gallery Cards page lists all Gallery card templates available for use in MSELs. A Gallery card template defines a reusable card category that can be pushed to Gallery during an exercise. Content developers can pull these templates into a MSEL from the **Gallery Cards** tab.

##### Add a Gallery Card Template

1. Under **Gallery Cards**, click **+** (**Add Gallery Card Template**).
2. In **Name**, enter the card name (for example, `Information Technology Sector`).
3. In **Card Description**, enter a brief description (for example, `Status of the Information Technology Sector`).
4. Click **Save**.

##### Edit, Delete, and Search for a Gallery Card Template

- **Edit:** Click **Edit** (pencil icon) next to the card template, make the desired changes, and click **Save**.
- **Delete:** Click **Delete** (trash can icon) next to the card template.
- **Search:** In the **Search** field, enter the name of the card template.

#### CITE Actions

The CITE Actions page lists all CITE action templates available for use in MSELs. A CITE action template defines a reusable task that teams complete during an exercise. Content developers can pull these templates into a MSEL from the **Actions** tab.

##### Add a CITE Action Template

1. Under **CITE Actions**, click **+** (**Add CITE Action Template**).
2. In **Description of the Action**, enter the action description (for example, `Score the incident`).
3. Click **Save**.

##### Edit, Delete, and Search for a CITE Action Template

- **Edit:** Click **Edit** (pencil icon) next to the action template, make the desired changes, and click **Save**.
- **Delete:** Click **Delete** (trash can icon) next to the action template.
- **Search:** In the **Search** field, enter the name of the action template.

#### CITE Duties

The CITE Duties page lists all CITE duty templates available for use in MSELs. A CITE duty template defines a reusable role or responsibility assigned to team members during an exercise. Content developers can pull these templates into a MSEL from the [Duties](#duties) tab.

##### Add a CITE Duty Template

1. Under **CITE Duties**, click **+** (**Add CITE Duty Template**).
2. In **Name**, enter the duty name (for example, `Reviewer`).
3. Click **Save**.

##### Edit, Delete, and Search for a CITE Duty Template

- **Edit:** Click **Edit** (pencil icon) next to the duty template, make the desired changes, and click **Save**.
- **Delete:** Click **Delete** (trash can icon) next to the duty template.
- **Search:** In the **Search** field, enter the name of the duty template.

#### Player Apps

The Player Application Templates page lists the Player application templates Blueprint stores for use in MSELs. A Player application template defines a reusable application, such as the VM UI or a Gallery exhibit, with its URL, icon, and display settings. Content developers add a copy of a template to a MSEL from the [Player Apps](#player-apps) tab. Changing or deleting the template later doesn't change the MSELs that already have a copy.

Viewing this page requires the `ViewPlayerApplications` permission, and changing templates requires `ManagePlayerApplications`.

##### Add a Player Application Template

1. Under **Player Apps**, click **+** (**Add a template Player Application**).
2. Fill in **Name**, **URL** (required), and **Icon URL**, and set **Embeddable** and **Load in Background**. The fields and URL variables are the same as for a [Player app](#add-a-player-app), for example `{vmUrl}/views/{playerViewId}{theme}`.
3. Click **Save**.

##### Edit, Delete, Upload, and Download Player Application Templates

- **Edit:** Click **Edit** (pencil icon) next to the template, make the desired changes, and click **Save**.
- **Delete:** Click **Delete** (trash can icon) next to the template, then click **Yes**.
- **Upload:** Click **Upload Player Application templates from JSON** and choose a file downloaded from this page. Every application in the file becomes a new template.
- **Download:** Click **Download Player Application templates as JSON**, select the templates, and download them as `player-application-templates.json`.

#### Technique Frameworks

The **Technique Frameworks** page (**Techniques** in the Administration sidebar) holds the technique frameworks and their releases that MSELs pick techniques from, such as MITRE ATT&CK&reg;, MITRE ATLAS&trade;, MITRE CAPEC&trade;, and MITRE D3FEND&trade;. Blueprint ships no frameworks and knows none by name: an administrator defines each one, then imports its release files. Defining frameworks and importing, editing, and deleting releases requires the `ManageCompetencyFrameworks` permission. The page appears in the Administration sidebar only for users with `ViewCompetencyFrameworks`.

##### Define a Framework

A framework definition tells Blueprint how to recognize a release file, how to read it, and what to show with its content. The **Frameworks** table at the top of the page lists each definition's **Name**, **Domain**, **Family**, **File Format**, and number of **Releases**. Click a column heading to sort by it.

- **Add:** Click **Add a technique framework** (the plus icon) and fill in the dialog.
- **Import:** Click **Import technique framework definitions** (the upload icon) and choose a JSON file another installation exported. A file can hold one definition or a list of them.
- **Export:** Click the download icon on a framework's row to save its definition as JSON.
- **Edit:** Click the pencil on a framework's row. Releases already imported keep their techniques, and most of what they carry from the framework stays as imported: the technique and tactic links, the release's **Source** and terms links, and its group label. Only these follow the edit: `tacticOrder`, `weaknessUrlTemplate`, and the `mappings` relation and download settings. A framework with releases can't change its domain or family.
- **Delete:** Click the trash can. The framework's releases keep their techniques and show **No framework**.

The dialog has these fields:

- **Name** and **Description**.
- **Domain**: the domain its releases are filed under, such as `enterprise-attack` or `capec`. Each framework needs its own domain, and a MSEL pins one release per domain. A domain is either attack or defensive, never both: Blueprint refuses a framework, a release, or a MSEL technique that would put one domain in both families.
- **Family**: **Attack** or **Defensive**. Attack techniques go to a MSEL's **Attack Techniques** pool and defensive ones to its **Defensive Techniques** pool.
- **File Format**: **STIX bundle** or **JSON-LD ontology**, the two formats Blueprint reads.
- **Advanced (JSON)**: expand this section to see **Settings (JSON)**, everything else, as an exported definition holds it. Importing a definition file fills it in; to add a framework by hand, enter it here:
  - `match`: the conditions a file must meet to be a release of this framework. For a STIX bundle: `stixDomain` (the domain its techniques name in the `stix` setting `domainsProperty`), `referenceSource` and `idPrefix` (the source and id of its techniques' own external reference), or `collectionName` (the name of its object of the `stix` setting `collectionType`). For a JSON-LD ontology: `property` (a property its nodes carry) or `ontologyTitleContains`. Every condition given must hold, and at least one is required.
  - `stix` or `jsonLd`: how to read the file, such as the reference source that carries ids, whether techniques are grouped by tactics or by a pattern hierarchy, and statuses to skip. A JSON-LD ontology needs `idProperty`, `techniqueClass`, and `tacticType`, and may name the `publisherProperty` and `noticeProperty` its release's **Source** and **Notice** are read from. Grouping by a pattern hierarchy needs `idSource`, `abstractionProperty`, `groupAbstraction`, and `parentRefsProperty`.
  - For a STIX bundle, `stix` also names the object types and properties a publisher adds to STIX, since Blueprint assumes none: `tacticType` and `tacticShortNameProperty` (both required when techniques are grouped by tactics), `matrixType` and `matrixTacticRefsProperty` (the object listing the tactics in order, and its property that lists them), `collectionType` (required when `match` has `collectionName`) and `collectionVersionProperty` (the object naming the release and its version), `domainsProperty` (required when `match` has `stixDomain`), `platformsProperty`, `deprecatedProperty`, and `subTechniqueRelationship` (the relationship type from a sub-technique to its technique).
  - `mappings`: for a framework whose releases take a mappings file, the file's variable names and the relation it reads as, such as `countered by`.
  - `groupLabel` and `tacticOrder`: what the releases call their groups, and the order a countermeasure's tactics are shown in under an attack technique's mappings. A release's own tactics follow the order of its file.
  - `techniqueUrlTemplate` and `tacticUrlTemplate`: page addresses for techniques and tactics whose file gives none. `{id}` is the technique's or tactic's ID, such as `D3-CH`, and `{sourceId}` is its ID in the file: the STIX ID, or the ontology node's ID, such as `d3f:CredentialHardening`. A JSON-LD ontology's tactics have no ID of their own, so for a tactic `{id}` is its node ID too, such as `d3f:Harden`.
  - `weaknessUrlTemplate`: a weakness's page. `{fullId}` is the weakness ID as given, such as `CWE-89`, and `{id}` is the part after its letters-and-hyphen prefix, such as `89`.
  - `sourceUrl` and `termsUrl`: the publisher's website and terms of use, given to each release imported as this framework.
  - `downloadHint` and `downloadUrl`: where to get the release files, shown when no release is imported.

##### Import a Release

1. Download the release file named in the framework's download hint. With no release imported, the page lists each framework's hint and link.
2. Click **Import a release file** (the upload icon) and choose the file. Blueprint reads the version from the file; fill in **Version** only for a file that doesn't name one.

Blueprint reads the file as the framework whose match conditions it meets. A file no framework matches is refused with "No technique framework matches this file. Add or import a framework definition first." When more than one framework matches, the import names them; pick one in **Read As** and import again.

Blueprint refuses a release that's already imported: uploading the same file, or the same domain and version, a second time answers that the release has already been imported and changes nothing. Each row shows the release's **Name**, **Framework**, **Domain**, **Version**, **Released** date, and its counts of **Tactics** and **Techniques**. The table pages 20 releases at a time and has a **Search** box; a search that matches nothing shows "No releases found". The trash can deletes a release no MSEL uses; a release that any MSEL's techniques come from stays until those MSELs upgrade or clear them.

A release imported before its framework was defined shows **No framework**. Give it one in its edit dialog, under **Framework**, which offers the frameworks of the release's domain and family.

##### Import Mappings

A framework whose definition has `mappings` takes a mappings file on each release, such as the D3FEND mappings between defensive techniques and the ATT&CK techniques they counter. A MSEL's mapping rows and **Suggested** defensive techniques draw on them.

1. Download the mappings file for the release's version. While a release has none, the page shows the framework's hint and the address for that version under the table.
2. On the release's row, click **Import mappings** and choose the file.

Blueprint folds the file's rows into one mapping per pair of source technique and release technique, weighted by how many distinct paths link them. The import report counts the rows read, the mappings stored, the mappings skipped because this release lacks their technique, and the source techniques covered. The row then shows **N mappings**. Importing again replaces the release's mappings, and deleting the release removes them.

##### Edit a Release

A release's **Source** and **Notice** come from the file it was imported from, so Blueprint shows only what the publisher's file says. A release with no notice in its file, such as MITRE ATLAS, or one from another publisher, carries none until you give it one. A release takes its **Terms of Use** link and website from its framework's definition; you can change them on the release. To edit a release, click the pencil on its row and fill in the **Edit Release** dialog:

- **Framework**: the framework definition the release belongs to, or **No framework**.
- **Source**: who publishes the release.
- **Source URL**: the publisher's website, an `http` or `https` address.
- **Notice**: the copyright and trademark text the publisher's terms ask for. Put each sentence group on its own line.
- **Terms URL**: the publisher's terms of use, an `http` or `https` address.

Leave a field blank to clear it. The change shows in the release's **Copyright & terms** dialog straight away. Only these fields change: the release's techniques, version, and every MSEL's pool stay as they were. A release keeps the notice it was imported with, and the dialog has no way to reset it; import the newer release instead.

##### Attribution

A publisher's terms of use may require that its content carry a notice. Each release carries its own: its **Source**, a **Notice**, and a link to its **Terms of Use**. Blueprint takes the source and notice from the imported file, such as the statement the MITRE ATT&CK and CAPEC bundles carry, or the comment of the D3FEND ontology. It writes none of its own wording. Each release shows a **Copyright & terms** link that opens a dialog with its source, its full notice, a **Terms of Use** link and a link to the publisher's website, when the release carries them. On the **Technique Frameworks** page, click a release's row to show its link under the row. On a MSEL's **Techniques** tab, each pinned release has the link under its row, above its techniques. A release that carries no notice, terms link or source link shows no link, and on the **Technique Frameworks** page a line says so.

#### Users

The following image shows the Users Administration Page. Here, administrators can add and delete users. Additionally, administrators can assign the necessary permissions to each user.

Each user has one system role: **Administrator**, **Content Developer**, **Observer**, or a custom role. See [Permissions and Roles](#permissions-and-roles) for what each role can do. MSEL roles are set on each MSEL's **Contributors** tab, not here.

![Blueprint Users Admin OE](img/blueprintUsersAdmin-v4.png)

##### Add a User

If the exercise administrator has granted the appropriate permissions, follow these steps to add a user.

![Blueprint Add User OE](img/blueprintAddUser-v3.png)

1. Under the Users Administration View, click **+**.
2. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field         | Data Type | Description            | Example                              |
| ------------- | --------- | ---------------------- | ------------------------------------ |
| **User ID**   | GUID      | Unique ID for the user | 9dd4e3d8-5098-4b0a-9216-697cda5553f8 |
| **User Name** | String    | User name identifier   | user-2                               |

Click the **Save** icon (a user with a **+** sign), then select the permissions you want to assign by checking the boxes next to the user's name.

##### Delete a User

To delete a user, follow these steps:

1. Click the **Gear** icon in the top-right corner.
2. Under the Users Administration View, select the user you want to delete and click the **Trash Can** next to the user.

##### Search for a User

To search for a specific user, follow these steps:

1. Click the **Gear** icon in the top-right corner.
2. Under the Users Administration View, click the **Search Bar** and type the name of the desired user.

#### Roles

<!-- TODO: Document Roles administration page -->

#### Groups

<!-- TODO: Document Groups administration page -->

## User Guide

Content developers use Blueprint to build and manage MSELs.

### Event Dashboard

The **Event Dashboard** is Blueprint's homepage. At the top, three cards describe what Blueprint does: **Competency-Based Assessment**, **Collaborative Planning**, and **Hands-On and Tabletop Exercises**. Click one to read more.

Below them is a card for each thing a user can do: **Join**, **Build**, **Assess**, and **Facilitate**. Each card shows how many events it applies to. A card with nothing to open is greyed out, says why, and can't be clicked. The cards are links, so middle-click, Ctrl+click, or the browser's **Open link in new tab** opens a card's page in a new tab, and Enter opens a focused card. Each page's browser tab is titled like its card: **Join Events**, **Manage Events**, **Assess Events**, or **Facilitate Events**.

While data loads, an **Initializing Data** card is displayed with a progress spinner. If the user's MSELs can't be loaded, a **Not Loaded** card says so; reload the page to try again.

The **Build**, **Assess**, and **Facilitate** cards count only the MSELs of the user's [units](#units) and those the user created; **Build** also counts the templates for a user with `CreateMsels` or `ViewMsels`. A user who can open another MSEL, for example with the `ViewMsels` permission, opens it by its URL.

#### Join an Event

The **Join** card (*Active Exercises*) counts the in-progress events the user can join. Click **Join Events** to go to `/join`, which shows a card for each of those events with its name and description. A name or description too long for the card ends in an ellipsis; hover over it, or tab to it, to see it in full. Click **Join** on a card to open the event in Player. **Join** is a link, so it can also be opened in a new tab. When there is nothing to join, the card says **No active events available to join**.

#### Start an Event

The Event Dashboard doesn't list templates to launch, so there is no **Launch** card. To start an event from a template, open an invitation link. On an approved template MSEL's [Invitations](#invitations) tab, click the **Copy Invitation Link** button next to an invitation to copy a `/launch` link for that invitation's team. Opening the link launches the event, creates its teams in a new Player view, and proceeds to Player.

#### Manage an Event

The **Build** card (*Design & Planning*) counts the user's MSELs and templates. It opens for a user who has one of them or holds the `CreateMsels` permission; otherwise it says **You have no events to build, and no permission to create one**. Click **Manage Events** to go to `/build`, where the user can create, edit, delete, and open MSELs.

#### Assess an Event

The **Assess** card (*Evaluation & Scoring*) counts the running (`Deployed`) MSELs the user can assess: as an Owner or Evaluator of the MSEL (a MSEL's creator counts as its Owner), or any MSEL with the `CreateMsels` permission. When none is running, it says **No running events available to assess**, or **You are not an assessor on any event** for a user who can assess none. Click **Assess Events** to go to `/assess`, which shows a card for each running event the user can assess, with its name, description, and number of competencies. Click **Assess** on a card to open that event's [Assessor View](#assessor-view). An event with no competencies says **No competencies to assess** but still opens, because its Assessor View still shows the xAPI evidence and **Checkbox** data fields. When there is nothing to assess, the page shows **No running events available to assess**.

#### Facilitate an Event

The **Facilitate** card (*Moves & Automation*) counts the running (`Deployed`) MSELs whose Facilitator View the user can open: as an Owner, Facilitator, Editor, or Approver of the MSEL, or with the `ViewMsels` permission. When none is running, it says **No running events available to facilitate**, or **You are not a facilitator on any event** for a user who can open none. Click **Facilitate Events** to go to `/facilitate`, which shows a card for each running exercise the user can facilitate. Click **Facilitate** on a card to open that exercise's [Facilitator View](#facilitator-view). When there is nothing to facilitate, the page shows **No running exercises available to facilitate**.

### Player Manage Event Page

!!! note

    Most invitation management now happens directly from the MSEL's [Invitations](#invitations) tab in Blueprint. The Player Manage Event application described below is still used by participants after a launched event is running, but MSEL owners typically create and manage invitations in Blueprint before launch.

When a user starts an event (as described above), Blueprint adds a **Manage Event** application to the left side panel of the Player view. The Manage Event application lets the user change the event end time, end the event, and invite others to join.

![Blueprint End Event OE](img/blueprintEndEvent-v2.png)

#### Launched Event User Invitations

To invite other users to the launched event, follow these steps:

![Blueprint Launched Event Invites OE](img/blueprintEventInvitations.png)

1. Navigate to the **Manage Event** application from Player's side panel.
2. Click **Invite Others**.
3. Fill the fields as necessary following the Data Format Table specifications.

#### Data Format Table

| Field                                                      | Data Type     | Description                                       | Example                              |
| ---------------------------------------------------------- | ------------- | ------------------------------------------------- | ------------------------------------ |
| **Team**                                                   | Dropdown Text | User's team                                       | SEI - Software Engineering Institute |
| **Email Domain**                                           | String        | User's email domain tied to the invitation        | @sei.cmu.edu                         |
| **Expiration Date/Time**                                   | Datetime      | Date/Time when the invitation should expire       | 04/20/2024 11:17:25                  |
| **Maximum Number of Users Allowed to Use this Invitation** | Integer       | Number of users allowed to use the invitation     | 5                                    |
| **Can Invite Others to this team**                         | Boolean       | Allows new users to invite others to the exercise | False                                |

After you've added all desired configurations, click **Save**.

#### Ending a Launched Event

To end an event, follow these steps:

1. Navigate to the **Manage Event** application from Player's side panel.
2. Click **End Event**.
3. On the confirmation screen, click **Yes** to successfully end the event.

### MSEL Catalog

The MSEL Catalog shows created MSELs. Users can select a MSEL to work on, create a new one, and delete an existing one.

![Blueprint MSEL Catalog](img/blueprintDashboard-v4.png)

#### Create or Upload a MSEL

Two actions are available in the MSEL list table header:

- **Add blank MSEL** (**+** icon): creates a new MSEL with default settings. The new MSEL appears with status `Pending` and a description such as "Created from Default Settings by [username]".
- **Upload a new MSEL from a file** (upload icon): choose **Upload xlsx file** or **Upload JSON file**, then select the file to create a new MSEL from its contents. A `.json` file is one exported with **Download JSON file** from a MSEL's row actions. Blueprint refuses a file that isn't valid JSON or isn't a Blueprint MSEL, and creates nothing.

##### JSON Import Report

After a JSON upload, Blueprint shows a report for the imported MSEL:

- **Imported:** the number of **Moves**, **Scenario Events**, **Cards**, **Teams**, **Data Fields**, and **Pages** created.
- **Changed:** what Blueprint adjusted to fit this Blueprint, such as a new name when a MSEL with the file's name already exists, a CITE scoring model or team type linked by name, team members that could not be imported, and which integrations are on.
- **Failed:** steps that could not be completed, such as checking the scoring model in CITE, with what to do before pushing.

Competencies come across by code, not by ID, because each Blueprint gives its competencies its own IDs. The MSEL's and its teams' [competencies](#competencies) link to the competency in this Blueprint that has the same framework code and competency code; a file from an older Blueprint, which has no codes, keeps only the links to competencies this Blueprint already has. Blueprint drops a competency it does not have, and **Changed** says how many links it dropped and names any missing competency frameworks. To keep those competencies, import the frameworks in the Administration Competencies page, then add the competencies to the MSEL and its teams again. **Competency** data fields keep only the competencies the import kept; **Changed** counts the options and scenario event values it removed.

If Blueprint can't save the file, it imports nothing and names what it refused, for example `The MSEL could not be imported because the file has the same row twice in card_teams (IX_card_teams_team_id_card_id). Nothing was imported.`

Click **Open MSEL** to open the new MSEL, or **Close** to stay on the MSEL list.

#### Filter Display

Use the filter options to narrow down MSELs shown in the catalog.

##### Types

Filter MSELs by categorization. Options are: All Types, Templates, and Not Templates.

##### Statuses

Filter MSELs by current status. Options are: `All Statuses`, `Pending`, `Entered`, `Approved`, `Deployed`, and `Completed`.

!!! note

    The filter dropdown uses `Completed` (past tense). The MSEL Status dropdown on the Config tab (see [Basic Information](#basic-information)) uses `Complete` and also exposes `Archived`. Both names refer to the same lifecycle state; the filter simply does not expose Archived MSELs by default.

##### Search

Search for a specific MSEL by name.

The MSEL list header also exposes:

- **Show only MSELs I own or have access to** toggle (funnel icon with subtitle **All MSELs** / **My MSELs**): for admins, switches between viewing every MSEL and only MSELs the user owns or contributes to.
- **Administration** gear: opens the Administration View (see [Administrator Guide](#administrator-guide)).

#### MSEL Row Actions

Each MSEL row in the catalog exposes four icon buttons in the first column:

- **Download** (down-arrow icon): choose **Download xlsx file** or **Download JSON file** to export the MSEL. A `.json` export can be uploaded again with **Upload JSON file**.
- **Upload .xlsx file to [MSEL name]** (up-arrow icon): replaces the MSEL's contents with data from the chosen file.
- **Delete [MSEL name]** (trash can icon): permanently removes the MSEL and its associated data. Template MSELs cannot be deleted; the trash can is disabled for them.
- **Copy [MSEL name]** (copy icon): duplicates the MSEL into a new, editable copy.

Click the MSEL's name (a link in the Name column) to open it for editing. The Description column shows one line of each description; hover over a shortened one to see it in full.

!!! important

    When importing MSELs into Blueprint, verify that events and settings align with your preferences. Some fields may require reconfiguration after import.

### MSEL Definition

After uploading or creating a MSEL, users can edit any information and add additional information to the MSEL. Users edit the same MSEL, instead of working on separate copies and sending edits to one person. This ensures everyone has the same version during the live scenario.

#### Basic Information

On this tab, users can edit and configure MSEL settings, as well as enable/disable integrations.

![Blueprint Info Tab OE](img/blueprintBasicInfo-v5.png)

To edit the MSEL's basic information and configuration, follow these steps:

1. Navigate to the **Info** tab.
2. Ensure you are in the **Config** section.
3. Fill the fields as necessary following the Data Format Table specifications.

#### Data Format Table

| Field | Data Type | Description | Example |
| --- | --- | --- | --- |
| **Name** | String (max 70 characters) | Name of the MSEL | `Hurricane Delta MSEL` |
| **Description** | String (max 600 characters) | Details and/or characteristics of the MSEL | `Hurricane Delta Fort Myers Scenario` |
| **Is a Template** | Boolean | Marks this MSEL as a reusable template for creating new MSELs. Template MSELs cannot be deleted. | `True` |
| **Hide individual names from assessors** | Boolean | Shows only the team on the xAPI statements in the [Assessor View](#assessor-view) to users with the **Editor**, **Approver**, or **Evaluator** role. The MSEL's Owners and System Admins still see the names, and the Learning Record Store (LRS) still records them. You can change it while the MSEL is deployed. | `True` |
| **Set a Start Time** | Boolean | When checked, exposes a **Start Date / Time** picker and schedules a specific start moment for the MSEL. When unchecked, the MSEL is open-ended. | `True` |
| **Start Date / Time** | Datetime | Start date/time of the MSEL (only visible when **Set a Start Time** is checked). | `09/10/2024 20:00:00` |
| **Duration (d / h / m)** | Integer × 3 | End time relative to the start, expressed as days / hours / minutes. Click **+** to increment or type directly into each field. | `1 d 12 h 00 m` |
| **Applications to Integrate** | Boolean checkboxes | Enable any of: Player, Gallery, CITE, Caster. Enabling an integration activates additional MSEL sidebar tabs for that app. Caster requires Player. | Player: `True`, CITE: `True` |
| **MSEL Status** | Dropdown | MSEL lifecycle state: `Pending`, `Entered`, `Approved`, `Complete`, `Archived`. Blueprint sets `Pushing` and `Pulling` itself while it pushes or removes integrations, and `Deployed` once they are pushed; while the MSEL is in one of those, the dropdown is locked. | `Approved` |
| **Header Row Metadata (Height)** | Integer | Height of the header row when exporting this MSEL to `.xlsx`. | `30` |
| **Difficulty Rating** | Dropdown | Metadata tag describing the exercise's difficulty. | (per framework) |
| **Exercise Purpose** | Dropdown | Metadata tag describing why the exercise is being run. | (per framework) |
| **Exercise Mode** | Dropdown | Metadata tag describing how the exercise is delivered. | (per framework) |
| **Subject** | String | Free-text subject tags. | `incident response, network defense` |
| **Keywords** | String | Searchable keyword tags. | `ransomware, financial services` |
| **Date Created** | Date (read-only) | Date this MSEL was first saved. | `2026-05-08` |
| **Created By** | String (read-only) | Name of the user who created this MSEL. | `Admin User` |

To save Config-tab changes, click **Save Changes** at the top of the tab. **Cancel Changes** reverts unsaved edits. Both buttons are disabled until a change is made.

#### Direct-Access URLs

The Config tab exposes five copyable, shareable URLs. Each row shows a **Copy** (clipboard) button and a direct link.

- **Exercise View URL** (`http://<host>/msel/{mselId}/view`): use this URL for direct read-only access to the Exercise MSEL (see [Exercise View](#exercise-view)).
- **MSEL Starter URL** (`http://<host>/starter/?msel={mselId}`): use this URL for direct access to edit the Scenario Events list in starter mode.
- **Assessor View URL** (`http://<host>/assess/?msel={mselId}`): use this URL for direct access to the Assessor View (see [Assessor View](#assessor-view)).
- **Facilitator View URL** (`http://<host>/facilitate/?msel={mselId}`): use this URL for direct access to the Facilitator View (see [Facilitator View](#facilitator-view)).
- **Tasks Page URL** (`http://<host>/msel/{mselId}/tasks`): the page where participants run the tasks marked for them (see [Tasks Page](#tasks-page)).

#### Associating Competencies with a MSEL

The Config tab includes a **Competencies** row that points the user at the MSEL's [Competencies](#competencies) tab, where a competency framework can be attached to the MSEL.

#### Metadata

The **Metadata** block on the Config tab captures non-functional descriptors that help with searching and filtering MSEL catalogs: **Difficulty Rating**, **Exercise Purpose**, **Exercise Mode**, **Subject** (free text), and **Keywords** (free text).

#### Integrations

- **[Gallery](#glossary):** Blueprint will add the collections, exhibits, cards, articles, teams, and users specified on the MSEL. To learn more about this integration, reference the [Gallery](#gallery) section.
- **[CITE](#glossary):** Blueprint will add the evaluation, built from the MSEL's [scoring model](#scoring-model), with the moves, actions, roles, teams, and users specified on the MSEL. To learn more about this integration, reference the [CITE](#cite) section.
- **[Player](#glossary):** Blueprint will create the Player view, with the teams, users, and applications specified on the MSEL. To learn more about this integration, reference the [Player](#player) section.
- **[Caster](#glossary):** Blueprint will deploy the MSEL's virtual machine topology from a Caster directory into a new Caster workspace, with the VMs added to the Player view and its teams. To learn more about this integration, reference the [Caster](#caster) section.

Blueprint no longer integrates with Steamfitter. It runs the MSEL's [automation tasks](#automation-tasks) itself.

#### MSEL Pages

Beyond the **Config** section, the **Info** tab is a container for user-authored notes pages. Click **Add Page** on the Info tab to create a new page; each page can be restricted to elevated users or exposed to every MSEL user.

![Blueprint Notes Tab OE](img/blueprintNotes-v3.png)

To add MSEL notes, follow these steps:

1. Navigate to the **Info** tab.
2. Click **Add Page**.
3. Fill the fields as necessary following the Data Format Table specifications.

#### Data Format Table

| Field                                 | Data Type | Description                                                                | Example                         |
| ------------------------------------- | --------- | -------------------------------------------------------------------------- | ------------------------------- |
| **Page Name**                         | String    | Name of the Page                                                           | Core Planning Group Notes       |
| **All MSEL users can view this page** | Boolean   | Enable other users who don't have elevated permissions to access this page | True                            |
| **Notes**                             | Rich Text | Field to add page notes                                                    | Next meeting is on 12/7 at 0800 |

After you've made your changes, click the **checkmark** to save the page.

#### Contributors

On this tab, users can add contributor units and give each unit member their **MSEL Roles** for building and managing the MSEL. A member of a contributor unit sees the MSEL in the `/build` list, and can open it, only while they hold at least one MSEL role on it. The MSEL's creator always has access as its Owner.

![Blueprint Contributors Tab OE](img/blueprintAddContributors-v2.png)

##### Add a Contributor

To add a contributor unit to the MSEL, follow these steps:

1. Navigate to the **Contributors** tab.
2. Click **Add a Contributor Unit**, then select the unit you want to add.
3. After selecting the unit, click the **+** button.

Adding a unit gives each of its members who has no role on the MSEL the **Viewer** role, so the whole unit can open the MSEL. Change their **MSEL Roles** to give them more.

##### Remove a Contributor

To remove a contributor unit from the MSEL, follow these steps:

1. Navigate to the **Contributors** tab.
2. Select the team you want to remove and click the **-** button.

Removing a unit takes the MSEL away from its members. The roles they held stay recorded, and come back if you add the unit again.

Now that you've added the unit to the MSEL, members can view and edit it based on each unit member's role. Removing a member's last role in **MSEL Roles** takes away their access to the MSEL on the `/build` page.

The available roles are:

- **[`Editor`](#glossary):** Can edit the events assigned to them by the MSEL owner, but not other events. They cannot delete events or create new events.
- **[`Approver`](#glossary):** Can view and edit the MSEL, and will have the added feature of approving a MSEL.
- **[`Move Editor`](#glossary):** Can edit moves on the MSEL, as well as increment them during an exercise.
- **[`Owner`](#glossary):** Owner of the MSEL, can view and edit the MSEL, as well as perform all of the functionalities that the MSEL provides (e.g., Add Teams, Add Integrations, Events).
- **[`Facilitator`](#glossary):** Runs the exercise on the [Facilitator View](#facilitator-view): starts moves and groups, runs, cancels, and reruns automation tasks, and pauses automation. A Facilitator can view the MSEL but not edit it.
- **[`Evaluator`](#glossary):** Rates the teams against the MSEL's competencies in the [Assessor View](#assessor-view), and can check or clear **Checkbox** data fields there.
- **[`Viewer`](#glossary):** Can open the MSEL from the `/build` list and view it read-only, but can't edit it.

A user on one of the MSEL's teams with no MSEL role is a participant. Once you push the MSEL, they see the [Exercise View](#exercise-view). They can also open the MSEL's [Tasks Page](#tasks-page), which you add to their Player view as an app, to run the tasks marked **Participants can run it**.

#### Competencies

On the **Competencies** tab, MSEL owners attach a competency framework (defined in the Administration Competencies page) and select which work roles, tasks, and specific knowledge, skills, and abilities apply to the MSEL. Selected competencies can then be associated with teams and scenario events, enabling assessment during the Assessor View.

##### Select a Competency Framework

1. Navigate to the **Competencies** tab.
2. In **Competency Framework**, select a framework from the dropdown. If no frameworks appear, define one in the Administration Competencies page.

##### Add Competencies to the MSEL

1. Expand the **Add Competencies** region.
2. Browse work roles and competencies from the selected framework and select the items that apply to this MSEL.

##### View MSEL Competencies

Expand the **MSEL Competencies** region to see the table of competencies associated with the MSEL. Columns include **ID**, **Type**, **Framework**, **Name**, **Teams**, and **Events**. Use the search box to filter by name.

#### Techniques

On the **Techniques** tab, MSEL owners pool the techniques scenario events can name. **Attack Techniques** come from a MITRE ATT&CK&reg;, MITRE ATLAS&trade;, or MITRE CAPEC&trade; release and **Defensive Techniques** from a MITRE D3FEND&trade; release. Each section has its own release picker, **Attack Technique Release** or **Defensive Technique Release**, and each domain in the pool has its own pinned release and its own **Upgrade**. Scenario events name pooled techniques through two data field types: an **Attack Technique** field offers the attack pool, and a **Defensive Technique** field offers the defensive pool.

##### Add Techniques

1. In the section's release picker, pick a release. If none appears, an administrator imports them on the [Technique Frameworks](#technique-frameworks) page.
2. Expand **Add Techniques**. Filter by **Tactic** (**Category** for CAPEC), search by ID, name, or description, and clear **Sub-techniques** to list techniques only. Select the **ID**, **Name**, or group column heading to sort by it. For a CAPEC release, the search also matches the CWE IDs a pattern cites, so searching `CWE-89` finds the SQL injection patterns.
3. Check a technique to add it to the pool, or clear it to remove it. Every removal asks for confirmation. When scenario events name the technique, the message says so: the events keep the ID, but the pool no longer offers it.

The **MSEL Techniques** region lists the pool with each technique's **ID**, **Name**, **Tactics**, and the number of **Events** that name it. Select a column heading to sort by it, and page through the pool with the page controls. The **Search** box matches ID, name, description, and tactic names; the clear button empties it. A **Domain** filter and a **Tactic** filter (**Category** for CAPEC) narrow the list, and each shows only when the pool holds more than one value. The **Tactic** filter takes the singular of the group label the pinned releases share, and reads **Group** when they use different labels, such as ATT&CK tactics beside CAPEC categories. A group name that two domains both use is listed once per domain, for example `Impact (capec)`. When a search or filter hides every row, the region says "No matching techniques". Select a technique's name to open a dialog with its description, tactics, and platforms, and a link to its page when the file or its framework gives one. MSEL owners, and users who can manage MSELs, add, remove, and upgrade techniques; other users who can view the MSEL see the pool only.

To remove several techniques at once, check their rows, or check the heading box to select every technique the search and filters leave, across all pages, then select **Remove n**. Blueprint asks first, states the count, and then removes each one. Users who can't edit the MSEL see no check boxes.

A CAPEC release also lists each pattern's **Domains** of attack (Software, Hardware, and so on) where ATT&CK lists platforms. It adds a **Weaknesses** column that links each CWE ID to the page its framework's weakness template gives, and a **See also** column that links the pattern's OWASP and WASC pages.

##### Release Pinning and Upgrade

A MSEL's pool pins each domain to the release its first technique of that domain came from. A MSEL can hold techniques of several domains at once, for example `enterprise-attack`, `capec`, and `d3fend`, so a MSEL can plan T1190 Exploit Public-Facing Application beside CAPEC-66 SQL Injection. Blueprint refuses a technique from another release of a domain the MSEL already holds until you upgrade that domain, and the message names it. The **MSEL Techniques** region lists one row per domain in use with its pinned release. To upgrade, pick a newer release of that domain in the release picker; its row then offers **Upgrade &lt;domain&gt; to &lt;version&gt;**. Blueprint matches techniques by ID, removes and lists any the new release no longer has, and leaves the ID on scenario events that name them. Other domains keep their releases. When a section's pool holds more than one domain, each of its techniques shows its domain beside its ID, because the same ID can mean different techniques in ATT&CK Enterprise and ATT&CK Mobile. Each section decides on its own, so a MSEL with `enterprise-attack` and `d3fend` shows no domain labels.

##### Mappings of Each Attack Technique

Under each pooled attack technique, a row lists the defensive techniques a release's mappings join to it, under the relation the release's framework names, such as **Countered by** for D3FEND. The mappings come from the defensive release the MSEL's defensive techniques pin. Only a MSEL with no defensive techniques falls back to the newest defensive release with mappings. If the pinned release has no mappings, nothing falls back and the row says that release has no mappings. Expand the row to see them grouped by tactic in the order the framework gives, such as Model, Harden, Detect, Isolate, Deceive, Evict, Restore for D3FEND. Within each tactic, the number of artifact paths that link the pair ranks them. Hover over a name for the rationale, with the path count added, such as "hardens Credential; T1003.005 accesses Encrypted Credential (2 paths)." Each tactic shows its top three with **Show all N** for the rest. Check a countermeasure to add it to **Defensive Techniques**; one already there appears checked. When D3FEND maps nothing to a sub-technique, the row shows its parent technique's countermeasures and says so with **(from T1003)**.

An empty row says why: no defensive release exists, no mappings exist (**Import mappings** on the Technique Frameworks page), or the release maps nothing to that technique.

##### Attack Technique and Defensive Technique Data Fields

Add a data field of type **Attack Technique** or **Defensive Technique** on the MSEL's Data Fields tab to let scenario events name pooled techniques. In the event edit dialog, the field shows the chosen IDs as chips that link to each technique's page, as its framework's definition gives it. Where the event shows only the value, the IDs appear as plain text with the technique's name in a tooltip. **Select techniques** offers the pool with a search box. An ID the pool no longer offers stays on the event, marked as not in the MSEL's techniques.

When the event also has an **Attack Technique** value, a **Defensive Technique** field's list leads with a **Suggested** group: the pooled defensive techniques whose release's mappings counter the event's attack techniques, strongest first. The rest of the pool follows under **Other techniques**. Only pooled techniques appear as suggestions; add more on the Techniques tab.

#### Teams

On this tab, users can add and assign teams as well as their respective roles during an event to the MSEL.

![Blueprint Teams Tab OE](img/blueprintAddTeams-v3.png)

##### Add a Team

To add a team to the MSEL, follow these steps:

1. Navigate to the **Teams** tab.
2. Click **Add a Team**, then select the team you want to add.
3. After selecting the team, click the **+** button.

##### Remove a Team

To remove a team from the MSEL, follow these steps:

1. Navigate to the **Teams** tab.
2. Select the team you want to remove and click the **-** button.

Click a team to expand its **Team Members**. Each member's **Type** is their [CITE team role](#cite-team-roles), which decides what they can do in CITE. Check **Open Invite** on a team to let any of its members invite others to it.

#### Data Fields

On this tab, users can add data fields used on the MSEL. Compare these [data fields](#glossary) to the column fields on Excel spreadsheets.

![Blueprint Data Fields Tab OE](img/blueprintDataFields-v5.png)

There are two categories of Data Fields:

- **[System Defined](#glossary):** Added by default in MSEL creation, since data fields under this category are essential for MSEL features to work.
- **[User Defined](#glossary):** Added by the user on an as-needed basis.

##### Who Can Change Data Fields

| What | Who can change it |
| --- | --- |
| A user-defined data field and its option list | Users with EditMsels, the MSEL's Owner (including its creator), and its Editors |
| The **Move**, **Group**, **Execution Time**, and **Integration Target** rows | Users with EditMsels and the MSEL's Owner, because they are MSEL settings |
| **Make a template** from a data field | The above, with ManageDataFields as well |

For everyone else, including users with the Approver role, the tab is read-only. An Approver still edits and approves scenario events.

##### Add a Data Field

![Blueprint Add Data Fields OE](img/blueprintAddDataField.png)

To add a Data Field to the MSEL, follow these steps:

1. Navigate to the **Data Fields** tab.
2. Click the **+** icon from the top left of the screen.
3. Fill the fields as necessary following the Data Format Table specifications.

#### Data Format Table

| Field                                                      | Data Type     | Description                                                                                    | Example          |
| ---------------------------------------------------------- | ------------- | ---------------------------------------------------------------------------------------------- | ---------------- |
| **Display Order**                                          | Integer       | Indicate the order of the data field                                                           | 1                |
| **Name**                                                   | String        | Name of the data field                                                                         | Description      |
| **Data Type**                                              | Dropdown Text | Data type for the data field                                                                   | String           |
| **Use Option List**                                        | Boolean       | Add options to select when adding an event                                                     | True             |
| **Multi-select**                                           | Boolean       | With **Use Option List**, allow more than one option to be selected                            | False            |
| **Display on the Events list**                             | Boolean       | Display this data field on the Events list tab                                                 | True             |
| **Display on the Exercise View**                           | Boolean       | Display this data field on the Exercise View tab                                               | True             |
| **Information Data Field**                                 | Boolean       | Display this data field for information events                                                 | True             |
| **Facilitation Data Field**                                | Boolean       | Display this data field for facilitation events                                                | True             |
| **Display on "Default" edit tab**                          | Boolean       | Display this data field on the Default tab of the event edit dialog                            | True             |
| **Assessor View**                                          | Boolean       | Display this data field on the [Assessor View](#assessor-view)                                 | True             |
| **Facilitator View**                                       | Boolean       | Display this data field on the [Facilitator View](#facilitator-view)                           | True             |
| **Display for Content Developers and MSEL Owners Only!!!** | Boolean       | Display this data field for users who are Content Developers or MSEL Owners only               | True             |
| **Gallery Article Parameter**                              | Dropdown Text | If using the Gallery integration, select the Gallery parameter that aligns with the data field | Description      |
| **Column Metadata (Width)**                                | Integer       | Width of the column when displayed                                                             | 30               |
| **Cell Metadata (Color, Tint, Font-Weight)**               | String        | Column color and font style                                                                    | (Red, 20%, bold) |

After you've added all desired configurations, click **Save**.

##### Data Value Checks

Blueprint checks the values typed into these data field types. A value chosen from an option list is not checked.

| Data Type | Accepts | Example |
| --- | --- | --- |
| **IpAddress** | A single IPv4 or IPv6 address, without a prefix length | `192.0.2.10`, `2001:db8::10` |
| **Network** | A network in Classless Inter-Domain Routing (CIDR) form, with no host bits set. Blueprint suggests the corrected network when host bits are set. | `10.1.0.0/24`, `2001:db8::/48` |
| **Datetime** | A date and time chosen with the date picker | `09/10/2024 20:00:00` |

An event with a value that fails its check shows the problem under the field and cannot be saved until it is fixed. A Datetime value that is not a date, such as the text left behind when a field's type is changed to Datetime, is shown as is and marked **Not a date and time**. IpAddress and Network columns sort by address rather than alphabetically.

##### Delete a Data Field

To delete a Data Field from the MSEL, follow these steps:

1. Navigate to the **Data Fields** tab.
2. Select the data field you want to delete and click the **Trash Can**.

##### Edit a Data Field

To edit an existing Data Field, follow these steps:

1. Navigate to the **Data Fields** tab.
2. Select the data field you wish to edit and click **Edit** to make any changes to the existing configurations.
3. After making all necessary changes, click the **checkmark** to save them.

##### Search for a Data Field

To search for a specific Data Field, follow these steps:

1. Navigate to the **Data Fields** tab.
2. Click the **Search Bar** and add the name of the data field desired.

#### Organizations

On this tab, users add all related [organizations](#glossary) (with their information) used on the MSEL and the live exercise. Users can create organizations from scratch or from a template.

![Blueprint Organizations Tab OE](img/blueprintOrganizations-v4.png)

##### Add an Organization Card from Scratch

![Blueprint Add Organization OE](img/blueprintAddOrganization-v2.png)

To add an Organization Card from scratch, follow these steps:

1. Navigate to the **Organizations** tab.
2. Click **Add Organization**.
3. Select **New Organization** from the dropdown.
4. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field           | Data Type | Description                                                   | Example                                                                                                                                                             |
| --------------- | --------- | ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Name**        | String    | Name of the organization                                      | Twitter                                                                                                                                                             |
| **Short Name**  | String    | Organization's short name, such as an acronym                 | TW                                                                                                                                                                  |
| **Summary**     | String    | Organization's short summary                                  | Social media platform                                                                                                                                               |
| **Email**       | String    | Organization's email contact                                  | `user@twitter.com`                                                                                                                                                  |
| **Description** | Rich Text | Information, details, and characteristics of the organization | Twitter is a micro-blogging and social networking service on which users post and interact with messages known as "tweets", owned by American company Twitter, Inc. |

After you've added all desired configurations, click **Save**.

##### Add an Organization Card from Template

To create an organization from a template, follow these steps:

1. Navigate to the **Organizations** tab.
2. Click **Add Organization**.
3. Select the template you want to use from the dropdown.
4. Here, users can edit all necessary information to create a new organization.
5. After modifying the desired details, click **Save**.

##### Edit an Organization

To edit an existing organization, follow these steps:

1. Navigate to the **Organizations** tab.
2. Select the card you want to edit and click **Edit** next to the organization name.
3. Here, users can edit all necessary information.
4. Click **Save**.

##### Delete an Organization

To delete an organization, follow these steps:

1. Navigate to the **Organizations** tab.
2. Select the card you want to delete and click the **Trash Can** next to the organization name.

##### Search for an Organization

To search for a specific organization, follow these steps:

1. Navigate to the **Organizations** tab.
2. Click the **Search Bar** and type the name of the desired organization.

#### Moves

On this tab, users can add all related exercise [moves](#glossary) to the MSEL.

![Blueprint Moves Tab OE](img/blueprintMoves-v4.png)

##### Add a Move

![Blueprint Add Moves OE](img/blueprintAddMove-v3.png)

To add a move, follow these steps:

1. Navigate to the **Moves** tab.
2. Click the **+** icon.
3. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field                     | Data Type | Description                                               | Example                                  |
| ------------------------- | --------- | --------------------------------------------------------- | ---------------------------------------- |
| **Move Number**           | Integer   | Designated number for the move                            | 1                                        |
| **Start Date/Time**       | Datetime  | Start date/time of the move real-time                     | 11/20/2023, 09:00:00                     |
| **Move Description**      | String    | Information, details, and characteristics of the move     | Scene Setter                             |
| **Situation Date/Time**   | Datetime  | Start date/time of the move exercise-time                 | 1/24/2024, 14:18:27                      |
| **Situation Description** | Rich Text | Information, details, and characteristics of the exercise | Hurricane Delta has landed in Fort Myers |

After you've added all desired configurations, click **Save**.

##### How Events Belong to Moves

Each scenario event belongs to the last move whose **Start Date/Time** it has reached. The event list, the Assessor View, the xlsx export, and the Gallery and Steamfitter push all use this rule.

You can save moves and scenario events in any order while you build the MSEL. Before you push integrations, each move must start after the move numbered before it. Every scenario event must also start at or after the first move. Until then, **Push Integrations** is disabled, and the **Info** tab lists each problem to fix, such as "Move 0 and Move 1 start at the same time." or "2 scenario events start before Move 1, so they are in no move." The **Moves** tab lists every one of these problems too, including events before the first move and moves out of order, such as "Move 2 starts before Move 1." On a template, you must fix the same problems before anyone launches it.

In an older MSEL where two moves already share a start time, the events at that time belong to the higher-numbered move.

For a move 0 that sets the scene before STARTEX, start it before move 1. For example, start move 0 at 09:00 and move 1 (STARTEX) at 09:45. Gallery then shows move 1's articles only when the exhibit reaches move 1.

##### Edit a Move

To edit the move's details, follow these steps:

1. Navigate to the **Moves** tab.
2. Select the move you want to edit and click **Edit** for the corresponding move.
3. Here, users can edit all desired details.
4. Click **Save**.

##### Delete a Move

To delete a move from the MSEL, follow these steps:

1. Navigate to the **Moves** tab.
2. Select the move you want to delete and click the **Trash Can** for the corresponding move.

##### Search for a Move

To search for a specific move, follow these steps:

1. Navigate to the **Moves** tab.
2. Click the **Search Bar** and type the name of the desired move.

#### Scenario Events

On this tab, users can add all related events to the MSEL.

![Blueprint Events Tab OE](img/blueprintInjects-v2.png)

##### Add an Event

To add a new event, follow these steps:

1. Navigate to the **Events** tab.
2. Click the **Hamburger** icon found on the top left.
3. Click **Add New Event**.

On the **Default** tab, fill the fields as necessary following the Data Format Table specifications.

![Blueprint Add Event OE](img/blueprintAddInjects-v3.png)

##### Data Format Table

| Field               | Data Type     | Description                                                                  | Example                |
| ------------------- | ------------- | ---------------------------------------------------------------------------- | ---------------------- |
| **Control Number**  | String        | Event control number, used to identify and categorize events                 | `ADMIN-1`              |
| **Description**     | String        | Information, details, and characteristics of the event                       | `STARTEX`              |
| **Status**          | Dropdown Text | Approval status of the event used on the MSEL                                | `Approved`             |
| **Time**            | Datetime      | Start date/time of the move real-time                                        | `11/20/2023, 09:00:00` |
| **Move**            | Dropdown Text | Move number the event is part of                                             | `1`                    |
| **Group**           | Integer       | Groups events within a move, often times executed within the same time range | `1`                    |
| **Exercise Date**   | Datetime      | Start date/time of the move exercise-time                                    | `1/24/2024, 14:18:27`  |
| **Type**            | String        | Source type for the event                                                    | `Email`                |
| **Delivery Method** | Dropdown Text | How is the event delivered to participants                                   | `Email`                |

If not already completed on the previous tab, fill the fields from the **Advanced** tab following the Data Format Table specifications. This tab focuses on the MSEL's metadata and style.

![Blueprint Add Event Advanced OE](img/blueprintAddInjectsAdvanced.png)

##### Data Format Table

| Field                  | Data Type | Description                                                         | Example             |
| ---------------------- | --------- | ------------------------------------------------------------------- | ------------------- |
| **Exercise Date/Time** | Datetime  | Start date/time of the move exercise-time                           | 1/24/2024, 14:18:27 |
| **Row Metadata**       | Integer   | Defines the size of this event on the Events and Exercise View tabs | 15,199,21,133       |

If the MSEL owner enabled Gallery integration, the user should verify that all fields on the **Gallery** tab are complete, following the Data Format Table specifications below. This tab includes the fields required for the Gallery integration to function properly.

![Blueprint Add Event Gallery OE](img/blueprintAddInjectsGallery.png)

##### Data Format Table

| Field               | Data Type     | Description                                                                  | Example                                           |
| ------------------- | ------------- | ---------------------------------------------------------------------------- | ------------------------------------------------- |
| **Description**     | String        | Information, details, and characteristics of the event                       | STARTEX                                           |
| **Status**          | Dropdown Text | Approval status of the event used on the MSEL                                | Approved                                          |
| **Move**            | Dropdown Text | Move number that the event is part of                                        | 1                                                 |
| **Group**           | Integer       | Groups events within a move, often times executed within the same time range | 1                                                 |
| **Exercise Date**   | Datetime      | Start date/time of the move exercise-time                                    | 1/24/2024, 14:18:27                               |
| **Delivery Method** | Dropdown Text | How is the event delivered to participants                                   | Gallery                                           |
| **Title**           | String        | Title of the event                                                           | Bank Consortium Falls Victim to Ransomware Attack |
| **From Org**        | Dropdown Text | Select the organization that sends this event                                | CC News                                           |
| **To Org**          | Dropdown Text | Select the organization that receives this event                             | All                                               |

After you've added all desired configurations, click **Save**.

##### Add Color to an Event

To add a color to an existing event, follow these steps:

1. Navigate to the **Events** tab.
2. Select the event you want to edit and click the **Hamburger** icon next to it.
3. Hover over **Highlight**.
4. Here, users can select the desired color.

##### Edit an Event

To edit the event's details, follow these steps:

1. Navigate to the **Events** tab.
2. Select the event you want to edit and click the **Hamburger** icon next to it.
3. Click **Edit**. The system opens the same edit component used when creating a new event.
4. Make your changes, then click **Save**.

##### Delete an Event

To delete an event, follow these steps:

1. Navigate to the **Events** tab.
2. Select the event you want to delete and click the **Trash Can** icon next to it.

##### Search for an Event

To search for a specific event, follow these steps:

1. Navigate to the **Events** tab.
2. Click the **Search Bar** and type the name of the desired event.

#### Automation Tasks

An *automation task* is an action Blueprint runs during the exercise: a command on the exercise's VMs, a Player notification, a CITE or Gallery change, an email, or an HTTP request. A scenario event can have several tasks. They run when a Facilitator runs them, at the event's time, or after another task ends, and a facilitator follows them on the [Facilitator View](#facilitator-view).

Once a MSEL has a task, the **Events** tab shows an **Automation** column with the number of tasks on each event and how its newest test went. Hover over it to see each task's trigger, or click it to edit the tasks.

##### Add an Automation Task

To add a task to an event, follow these steps:

1. Navigate to the **Events** tab.
2. Select the event and click the **Hamburger** icon next to it, then click **Edit**.
3. Open the **Automation** tab and click **Add Task**.
4. Fill the fields as necessary following the Data Format Table specifications.
5. Click **Save**. The tasks are saved with the event.

Drag the tasks to change their order. A task's number on the tab is its place in that order.

##### Data Format Table

| Field | Data Type | Description | Example |
| --- | --- | --- | --- |
| **Name** | String | Name of the task, shown on the Facilitator View and the Tasks page | `Snapshot web-01` |
| **Description** | String | Optional. Shown with the name on the [Tasks page](#tasks-page) when participants can run the task | `Takes a snapshot of the web server` |
| **Action** | Dropdown | What the task does, listed by category. See [Actions](#actions-a-task-can-take). | **Create a snapshot** (under **VM**) |
| **VM mask** | String | For VM actions: part of the VMs' names, or VM ids separated by commas. The task runs on every VM of the Player view that matches, up to 50 by default (`Automation:MaxVmsPerTask`); a run whose mask matches more ends in an error. | `web-01` |
| *Action parameters* | Varies | The fields the action needs, such as the command and its arguments, or the notification text. Passwords, private keys, and HTTP headers are stored encrypted and never shown again: a stored one shows **•••• stored**, with **Replace** and **Clear**. Entering or replacing one needs the deployment to set `Automation:SecretKeys`; until then, Blueprint refuses the save. | `powershell.exe` |
| **Expected output** | String | For VM, Secure Shell (SSH), and HTTP actions: the task succeeds when its output contains this text, ignoring case; empty always matches. An HTTP error status, a failed guest command, or an SSH command that exits nonzero fails it whatever its output. The other actions decide for themselves: a Player notification, an email, and a CITE situation update succeed once sent, and setting the CITE move or the Gallery move and inject succeeds when the integration reaches it. | `snapshot created` |
| **Trigger** | Dropdown | When the task runs. See [Triggers](#triggers). | `On success of` |
| **Task** | Dropdown | With an **On … of** trigger, the task whose end starts this one, listed under **This event** (`1. Power on WS-01`) or **Other events** (`Event 4 › 1. Power on WS-01`) | `Event 4 › 1. Power on WS-01` |
| **Delay (s)** | Integer | Seconds to wait before running, once the task is triggered, by a Facilitator or participant too. A tested task runs at once; the saved tasks chained after it in a test still wait their delay. | `10` |
| **Expiration (s)** | Integer | Seconds each iteration may run on each VM before it expires. 0 uses the deployment's default, and a value above the deployment's maximum (`Automation:MaxExpirationSeconds`, 3600 by default) is cut to it. | `120` |
| **Iterations** | Integer | How many times to run the action, from 1 to 1000 | `1` |
| **Interval (s)** | Integer | Seconds between iterations. Shown only when **Iterations** is above 1. | `0` |
| **Until** | Dropdown | Run the iterations a set number of times (**Count**), **Until success**, or **Until failure**. Shown only when **Iterations** is above 1. | `Count` |
| **Score** | Integer | Points the task earns when it succeeds, from 0 to 100000. See [Scoring](#scoring). | `10` |
| **Enabled** | Boolean | Only an enabled task runs | `True` |
| **Repeatable** | Boolean | A task that is not repeatable cannot run again once it has succeeded in the exercise | `False` |
| **Participants can run it** | Boolean | Offer the task to the MSEL's teams on the [Tasks page](#tasks-page) | `False` |

**Delay (s)**, **Expiration (s)**, and **Interval (s)** can be at most 7 days (604800 seconds). A task with a value outside its range can't be saved.

Copying a MSEL keeps its tasks' passwords, private keys, and HTTP headers only for its Owner or an Editor, or a user with `EditMsels`. Anyone else who copies it, an Approver included, enters them again. A MSEL launched from a template never keeps them, so its owner enters them again.

##### Triggers

| Trigger | The task runs |
| --- | --- |
| **Manual** | When a Facilitator runs it, or starts its event's move or group and keeps it selected |
| **At event time** | At the MSEL's start time plus the event's time, plus the task's delay, while the MSEL is deployed and its automation is not paused |
| **On success of** | When the chosen task succeeds |
| **On failure of** | When the chosen task fails |
| **On completion of** | When the chosen task succeeds or fails |
| **On expiration of** | When the chosen task expires |

A canceled task, or one that ended in an error, triggers nothing. A triggered task that is already running, or that has succeeded and is not repeatable, is recorded as skipped instead of running again. A task can follow a task of another event in the MSEL, but a chain cannot loop back on itself. Deleting a task makes the tasks it triggered **Manual**, and so does copying events without the task that triggers them.

When Blueprint schedules an **At event time** task more than 5 minutes after its event time, by default (`Automation:MissedScheduleGraceSeconds`), it records the task as skipped instead of running it late. That happens, for example, after pushing a MSEL whose start time is long past, or when Blueprint was down at the event's time. A task scheduled in time still runs, plus its delay, even if Blueprint is busy and starts it later.

##### Actions a Task Can Take

| Category | Actions |
| --- | --- |
| **Blueprint** | Send a Player notification to the exercise's view, update the CITE situation, set the CITE move, set the Gallery move and inject |
| **VM** | Power on, power off, create, revert to, or delete a snapshot, run a command in the guest (or start one without waiting for its output), read a file, write a text file, upload a file from the server |
| **SSH** | Run a remote command, touch a file, remove files |
| **Email** | Send an email |
| **HTTP** | `GET`, `POST`, `PUT`, and `DELETE` requests |

VM actions use the exercise's Player view, so they need the Player integration. The CITE and Gallery actions use the MSEL's evaluation and exhibit. The hosts SSH and HTTP tasks may reach, and the mail server email tasks use, are set when Blueprint is deployed; see the [Blueprint Helm Chart README](https://github.com/cmu-sei/helm-charts/tree/main/charts/blueprint).

##### Test an Automation Task

Test a task before the exercise, against one of the Player views you can open in Player. The MSEL's Owner, an Editor or Approver, or a user with `EditMsels` can test its tasks:

1. On the event's **Automation** tab, click **Test Task**. To test an event's saved tasks from the **Events** tab instead, click the **Hamburger** icon next to the event and click **Test Automation…**.
2. Choose the **Player view** to test against. For a VM action, the dialog lists the VMs of that view the mask matches.
3. Check **Also run the saved tasks chained after it** to run the tasks it triggers as well.
4. Click **Run Test**. The results show each VM's status and output.

VM, SSH, email, HTTP, and Player notification actions run for real in a test (a notification goes to the Player view chosen). After the push, the MSEL's own Player view is the deployed exercise's. A user who can open it in Player can test against it, and the test acts on the exercise's VMs. That holds for an Editor or Approver too, who can't run tasks on the [Facilitator View](#facilitator-view). The dialog warns when the view chosen is the deployed exercise's. The CITE and Gallery actions only describe what they would do in a test, before the push and after it; they change the exercise's evaluation and exhibit only when the exercise runs them. Tests are not part of the exercise's history or score, and Blueprint keeps the last tests of each task, 20 by default (`Automation:TestRunsKeptPerTask`).

##### Upgrading from Steamfitter

Blueprint used to push each event's Steamfitter task to a Steamfitter scenario. The upgrade turns each of those tasks into an automation task on its event, and so does importing an older MSEL file:

- Only the tasks of events whose **Integration Target** included Steamfitter are enabled, since only those were pushed.
- Within a group, each task runs on completion of the one before it, and the first one is **Manual**, as the push chained them.
- A task participants could run in Steamfitter can still be run on the [Tasks page](#tasks-page).
- Importing a MSEL file drops all of its tasks' secrets (passwords, private keys, and HTTP headers), because a MSEL file holds no secrets. The import says how many tasks need one entered again.
- The database upgrade keeps the tasks' HTTP headers, and Blueprint encrypts them when it starts once the deployment sets `Automation:SecretKeys`. Until then, Blueprint logs a warning, the headers stay in plain text but are still sent when the task runs, and no password, key, or header can be entered or replaced.

Remove the integrations of deployed MSELs before the upgrade, or their Steamfitter scenarios are left behind.

#### Exercise View

While the **Events** tab lets MSEL owners and content developers manage events, the **Exercise View** tab gives participants read-only access to track current and future events during an exercise.

The Exercise View shows the data fields marked **Display on the Exercise View**. The **Move**, **Group**, **Execution Time**, and **Integration Target** rows on the **Data Fields** tab control those columns the same way. **Integration Target** shows where the push sends each event, for example Gallery. Participants see the column empty, because only contributors and users with the `ViewMsels` permission receive that value.

![Blueprint Exercise View OE](img/blueprintExerciseView-v3.png)

##### What Participants See

A participant is a member of one of the MSEL's teams who holds no role on the [Contributors](#contributors) tab. Blueprint sends a participant only what the Exercise View shows:

- Events not hidden on the Exercise View
- Data fields marked **Display on the Exercise View**
- MSEL pages marked **All MSEL users can view this page**

Participants don't receive the rest of the MSEL: hidden events, other data fields, organizations, CITE actions and duties, and Gallery cards. They also can't download the MSEL or copy it. Contributors and users with the `ViewMsels` permission see the whole MSEL.

To keep an event from participants until its move, click the eye icon on its row of the **Events** tab (**Hide event on the Exercise View**). Click it again when the move starts to show the event to participants.

##### Follow the Exercise

While the MSEL is deployed, the top row of the Exercise View shows where the exercise is, such as **Now: Move 1 · Group 0 · started 02:00 PM**, and when the next move is due, such as **Next: Move 2 at +00:30:00 (in 23 min)**. A move's row reads **Current · started 02:00 PM** for the current move, and **Completed** once a later move has started. The time is when the current group started. Facilitators start moves and groups on the [Facilitator View](#facilitator-view). Opened at its own URL, the Exercise View updates live as the MSEL changes, showing participants only what they may see.

Click the filter button on the top row to search the events.

#### Assessor View

The **Assessor View** tab is where Evaluators watch a live exercise and rate the participating teams against the MSEL's competencies. Each scenario event shows the xAPI statements the exercise applications recorded for it, beside a competency assessment where the Evaluator rates each competency and submits the rating as an xAPI competency assertion. The MSEL's content is read-only here; the only values an Evaluator can change are **Checkbox** data fields.

The Assessor View is also available outside the MSEL editor via the **Assessor View URL** on the Config tab (`/assess/?msel={mselId}`). It updates live while it is open.

##### Access

| MSEL Role | Access |
| --- | --- |
| **Owner**, **Evaluator** | View the Assessor View and check or clear **Checkbox** data fields |
| **Editor**, **Approver** | View the Assessor View |

A MSEL's creator counts as its Owner. System Admins have full access to every MSEL's Assessor View. Users with no role on the MSEL see **Access Denied**.

##### Choose What Assessors See

The Assessor View shows only the columns the MSEL owner marks for it. If none are marked, it shows **No data fields are marked as assessor-visible.** On the Assessor View tab inside the MSEL, it points at the **Data Fields** tab. Opened from its **Assessor View URL**, it offers **Open Data Fields** to users who can change the data fields (EditMsels, the MSEL's creator, or an Owner or Editor), and tells anyone else to ask the MSEL owner.

To choose the Assessor View columns, follow these steps:

1. Navigate to the **Data Fields** tab.
2. If the **Assess** column isn't shown, add it in **Display columns**.
3. Check the **Assess** column for each data field the assessors should see. The **Move**, **Group**, **Execution Time**, and **Integration Target** rows control those columns the same way.

To give assessors competencies to rate, attach a framework and its competencies on the [Competencies](#competencies) tab, then associate them with teams and scenario events. The rating levels come from the framework's default proficiency scale.

##### Review xAPI Evidence

Events are grouped under their move and group. Click a move, group, or event row to expand it, or press Enter or Space once it has the focus. Use **Expand All** (Ctrl+Shift+E) and **Collapse All** (Ctrl+Shift+C) in the toolbar above the table to open or close every row. While the MSEL is deployed, the toolbar also shows where the exercise is and when the next move is due, as the [Exercise View](#follow-the-exercise) does.

An expanded row shows **xAPI Evidence** on the left: the statements recorded for that move, group, or event, with their time, platform, actor, team, verb, and object. Click a statement to see its JSON, or click **Copy JSON** to copy it. Narrow the list with the **Team**, **Source** (Blueprint, CITE, Player, or Gallery), and **Verb** filters, and click **Refresh evidence** to load new statements.

When you check **Hide individual names from assessors** on the [Basic Information](#basic-information) tab, Blueprint leaves out who each statement is about for users with the **Editor**, **Approver**, or **Evaluator** role. The actor shows as **Team member**, and the team name stays, so assessors rate the team's work without seeing its members' names. The statement JSON doesn't have the names either. The assessor who submitted a rating keeps their name. The MSEL's Owners and System Admins still see every name, and the names stay in the LRS.

Repeated statements collapse into one row. Choose how in **Group by**, beside the filters:

- **Team** (the default): statements from the same platform, with the same verb, object, team, and result, share a row, whoever on the team made them. The actor reads as the first person and how many others, for example **Ann Analyst + 2 others**.
- **User**: the same, but each user's statements get their own row.
- **Off**: every statement is its own row.

A grouped row shows the first and last times and a count such as **×5**. Click it to list its statements in time order, each with its own JSON and **Copy JSON**, and click it again to close the list. Competency assertions, CITE submissions and scores, and any statement with a score always keep their own row. Grouping covers only the statements the filters leave, and the browser remembers the **Group by** choice.

When the MSEL hides participant names from assessors, the statements carry no names, so **Group by** offers only **Team** and **Off**, and a grouped row's actor reads **Team member**.

Click **Search Events** in the toolbar to search the events and filter them by the values of their data fields. Click it again (**Clear Search**) to close the search row, which clears the search and the field filters.

##### Submit a Competency Assessment

The **Competency Assessment** panel on the right of an expanded row lists the competencies associated with that move, group, or event. To rate them, follow these steps:

1. In **Assess Team**, select the team being assessed. Only teams associated with at least one of the listed competencies appear. When you filter the evidence to just one of those teams, **Assess Team** selects it, unless you already picked a team in **Assess Team**.
2. For each competency, select a **Rating** and optionally enter a **Comment**. Hover over the competency ID to see its name.
3. Click **Submit assertion** to submit one rating, or **Submit All** to submit every rated competency.

Each submitted rating is marked **Submitted**. Blueprint records it in the Learning Record Store (LRS) as an xAPI statement with the `asserted` verb, so xAPI must be configured for Blueprint.

##### Read Team Responses

When the MSEL uses CITE, the **Team Responses** panel sits beside **Competency Assessment** in an expanded row that has competencies. It shows what the team selected in **Assess Team** answered on its CITE scoring model for that move. Group and event rows show the answers for their move. The panel is read-only.

The panel shows the team's total score and the time of its last change. For each scoring category, it lists the selected options with their values, the team's comments, and the category score. When the scoring model uses them, the **Official** and **Team average** submissions follow the team's own. A team average says how many team members chose each option. The panel shows team answers only, never a single participant's answers.

Click **Refresh xAPI statements** to reload the panel along with the evidence. Instead of answers, the panel can show one of these messages:

| Message | Meaning |
| --- | --- |
| **Choose a team in Assess Team to see its CITE answers.** | No team is selected in **Assess Team**. |
| **Team has not answered.** | The team has not selected an option or written a comment for the move. |
| **This MSEL has not been pushed to CITE.** | Push the MSEL's integrations to create its CITE evaluation. |
| **This team has no CITE team type, so it is not in CITE.** | The push only creates CITE teams for teams with a CITE team type. |
| **No CITE move *N*. The move was added after the push.** | CITE has no move with this number. |
| **CITE is on move *N*, so move *M* has not started.** | The CITE evaluation has not reached this move. |
| **CITE refused Blueprint's service account.** or **CITE could not be reached.** | Blueprint reads CITE with its own service account, which must still own the evaluation. |

The MSEL's Owners, Editors, and Evaluators can see the panel. So can users with the **Approver** role on the MSEL, and users with the ViewMsels permission.

#### Facilitator View

The **Facilitator View** tab is where Facilitators run a live exercise. It lists the MSEL's moves and groups, each with its events, and an event's automation tasks open under it. From here a Facilitator starts each move and group, runs, cancels, and reruns tasks, and pauses the automation. The MSEL's content is read-only here.

The Facilitator View is also available outside the MSEL editor, at `/facilitate/?msel={mselId}`, and from the **Facilitate** card on the [Event Dashboard](#facilitate-an-event). It updates live while it is open.

##### Access

| MSEL Role | Access |
| --- | --- |
| **Owner**, **Facilitator** | Follow the exercise, run tasks, start moves and groups, and pause the automation |
| **Editor**, **Approver** | Follow the exercise |

A MSEL's creator counts as its Owner. Users with the `ViewMsels` permission can follow any MSEL's Facilitator View, and users with `EditMsels` can also act on it; Administrators have both, and so do Content Developers by default. The tab is hidden from everyone else, and its URL shows **Access Denied**. Evaluators use the [Assessor View](#assessor-view) instead. The actions are offered only while the MSEL is deployed.

##### Choose What Facilitators See

The top row shows where the exercise is (the current move and group, and when that group started), how many tasks failed, are running, or are waiting, the score when tasks offer points, and when the next move is due. Every move, group, and event has a row.

Click the filter button at the start of the top row to open the search row. It searches the events, and **Only events with tasks** hides the events without tasks. Every move row stays. A group row stays with **Only events with tasks**, but a search hides a group none of whose events match. Click the button again (**Clear Search**) to close the row, which clears the search and turns **Only events with tasks** off.

To choose the Facilitator View columns, follow these steps:

1. Navigate to the **Data Fields** tab.
2. If the **Facilitate** column isn't shown, add it in **Display columns**.
3. Check the **Facilitate** column for each data field the facilitators should see. The **Move**, **Group**, **Execution Time**, and **Integration Target** rows control those columns the same way.

When no data field is marked **Facilitate**, the view still lists the events, with a note on how to add columns.

##### Start a Move or Group

Starting a move or group takes the place of the move and inject tasks Blueprint used to add to the Steamfitter scenario. Click **Start Move** on a move's row, or **Start Group** on a group's row. Starting a move starts its group 0, so group 0 has no **Start Group** of its own, and a move's other groups offer **Start Group** only once the move is current, unless the move offers no **Start Move**. A move or group offers its button only when starting it does something: it moves the CITE evaluation (moves only) or the Gallery exhibit, or it has manual tasks to run. The dialog lists what starting it will do:

- **Start Move** sets the CITE evaluation to the move, and the Gallery exhibit to the move and inject 0.
- **Start Group** sets the Gallery exhibit to the move and that group's inject.
- **Start Move** offers the enabled **Manual** tasks of the move's group 0, and **Start Group** those of the group. They run one after another in their order. Clear the ones not to run.
- A task that is already running, or that has succeeded and is not repeatable, is listed but can't be checked, and the dialog says why.

Click **Start Move** or **Start Group** to confirm. The top row shows the new current move and group. A move or group starts once: its button gives way to **Current · started 02:00 PM**, and then to **Completed** once a later one starts.

If CITE or Gallery refuses the change, the move or group still starts, and the dialog says what was refused. Its row then reads **Failed start**; point to it to see what was refused. Click **Retry** to try the change again. A retry doesn't run the tasks again, and the move or group keeps the time it first started. For a failed **Start Move**, the move's group 0 also reads **Failed start**, and the move's row has the **Retry**. Until a retry succeeds, the exercise doesn't move on by itself to the groups that run on their own.

A move or group that has tasks due at their event time, but no manual tasks and nothing else to start, runs on its own and offers no button. When its event time comes, the exercise moves on to it as if it had been started: the top row of the Facilitator, Assessor, and Exercise Views shows it as the current move and group, and its row reads **Current · started 02:00 PM**. Its event time is the MSEL's start time plus the earliest event time in it; the tasks' delays don't count. The exercise doesn't move on by itself while the automation is paused. A group with no **Manual** or **At event time** tasks is passed over. The exercise never moves back, or past a move or group that a facilitator has to start. A move or group that runs on its own but comes after one of those reads **Auto Started at 02:00 PM** once its first task starts, and **Completed** once its tasks have all ended.

##### Run and Follow Tasks

Click an event that has tasks, or press Enter or Space once it has the focus, to see its tasks, with each one's trigger and every run of it in the exercise, newest first: its status, who or what started it, its VMs, when it ran, and its output, one line for each VM and iteration. **Expand All** and **Collapse All** on the top row open and close every event that has tasks.

- Click **Run** to run a task that has not run yet. A task that is already running cannot be started again until its run ends.
- Click **Cancel** to stop a run that is waiting or running.
- Click **Rerun**, on a task's newest run, to run the task again. A task that has succeeded and is not repeatable cannot be rerun.

The tasks a **Start Move** or **Start Group** runs go one after another, whatever each one's outcome: after a failure or an error, the next task runs. Canceling one of them stops the rest of the sequence. A run in progress when Blueprint stops is recorded as an error when it starts again, because whether it took effect is not known; it doesn't run again.

##### Pause the Automation

Click **Pause Automation** to hold the **At event time** tasks, and to stop participants from running tasks; the view says **Automation is paused**. A held task waits whether its time has come or it is between iterations. Only those tasks are held: tasks already running finish and still trigger the tasks that follow them, whoever started them, and Facilitators can still run tasks and start moves and groups.

Click **Resume Automation** to start again. The held tasks run then. A task whose event time came during the pause runs too, unless that time passed more than 5 minutes earlier, by default (`Automation:MissedScheduleGraceSeconds`); then it is recorded as skipped instead of running late. Before resuming, Blueprint lists any such tasks, with when each was due. To run them, click **Cancel**, which keeps the automation paused, and run them by hand first. A task run by hand since its event time has had its run, so resuming doesn't run it again or record it as skipped.

##### Scoring

A task that offers points earns them when its newest run in the exercise succeeds. The score the exercise can reach counts the best way each chain of tasks can go. For each task, that is its own points, plus the most its run can lead to:

- the tasks it triggers on completion, plus the better of those on success and those on failure;
- or the tasks it triggers on expiration, if they offer more.

The Facilitator View and the Tasks page show the score. When xAPI is configured, including `XApiOptions:IssuerUrl`, Blueprint records each exercise run of a task that ends in the Learning Record Store. It sends an xAPI `executed` statement, with the points the run earned if the task offers points. Skipped runs and tests are not recorded, and neither is a run canceled while it waits for its time or its next iteration; a run canceled once Blueprint has picked it up to run is.

#### Tasks Page

The Tasks page, at `/msel/{mselId}/tasks`, offers the members of the MSEL's teams the tasks marked **Participants can run it**, with each one's description, status, and points, and the exercise's score. To give participants the page, add it as a [Player app](#add-a-player-app) with the URL `{blueprintUrl}/msel/{blueprintMselId}/tasks`.

Click a task's **Run** button, and confirm, to run it. The task runs as part of the exercise, and so do the tasks it triggers. A task cannot be run while the exercise's automation is paused, while it is already running, or again once it has succeeded, unless it is repeatable; the page says why. Before the MSEL is pushed, the page shows **The exercise is not running.**

#### MSEL Playbook

The **MSEL Playbook** tab presents scenario events in a printable, page-at-a-time layout intended for offline reference by exercise controllers.

Each event page shows: **Execution Time** (absolute + offset), **Move**, **Group**, **Integration Target**, **Control Number**, **Simulated Time**, **Status**, **Summary**, **From Org**, **To Org**, **Card Id**, **Source Type**, **Source Name**, **Delivery Method**, and the **Description** with rendered rich-text content.

Pagination controls (**Previous page**, **Next page**, **Items per page**) appear at the top; the default is one event per page. Visual indicators mark the transition between moves.

Two print buttons appear next to the pagination controls. Each opens the browser's print dialog with only the playbook content.

- **Print Current Page** prints the events on the current page.
- **Print All Events** prints the full playbook:
  - A cover page with the MSEL image, or a band in the theme color when the MSEL has no image. Below it: the MSEL name and description; the start date and time, duration, number of moves and scenario events, and teams; the subject, educational level, and keywords when set; and a contents list of the sections that follow.
  - **Competencies**, when the MSEL has any: its competencies grouped by framework, each with its ID number and name, then each team's competencies.
  - Each MSEL page marked for the playbook, on its own page.
  - Each move on a new page, starting with **Move** and its number, its description, the **Situation Date/Time**, and the **Situation** briefing in a shaded box. The move's events follow.

Audio and video don't print: each player prints as a line saying the clip plays in Gallery, and its transcript prints open. Event tables don't split a row across pages. Every printed page has a footer with the MSEL name and the page number. The footer needs Chrome or Edge 131 or later.

#### Invitations

Users with Administrator, Content Developer, or designated MSEL contributor roles can create invitations from the Invitations tab. These invitations allow others to join or start the MSEL event.

You can specify email domains and a maximum number of users on the invitations. Invitations link to specific teams added to the MSEL. When users join the event using an invitation, the system assigns them to the corresponding team for the duration of the event.

![Blueprint Invitations OE](img/blueprintInvitations-v2.png)

##### Add an Invitation

![Blueprint Add Invitations OE](img/blueprintAddInvitations.png)

To add a new invitation, follow these steps:

1. Navigate to the **Invitations** tab.
2. Click **Invite Others**.
3. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field                                                      | Data Type     | Description                                                                                                          | Example                              |
| ---------------------------------------------------------- | ------------- | -------------------------------------------------------------------------------------------------------------------- | ------------------------------------ |
| **Team**                                                   | Dropdown Text | Team tied to the invitation                                                                                          | SEI - Software Engineering Institute |
| **Email Domain**                                           | String        | User's email domain                                                                                                  | `@sei.cmu.edu`                       |
| **Expiration Date/Time**                                   | Datetime      | Date and time when the invitation should expire                                                                      | 04/15/2024 15:12:03                  |
| **Maximum Number of Users Allowed to Use this Invitation** | Integer       | Number of users that can use the invitation                                                                          | 5                                    |
| **Can Invite others to this Team**                         | Boolean       | Permission to add others to the team                                                                                 | False                                |
| **CITE Team Role**                                         | Dropdown Text | With CITE, the [CITE team role](#cite-team-roles) people who join through this invitation get. Starts at **Member**. | Contributor                          |

After you've added all desired configurations, click **Save**.

##### Edit an Invitation

To edit an invitation, follow these steps:

1. Navigate to the **Invitations** tab.
2. Select the invitation you want to edit and click **Edit**. The system opens the same edit component used when creating a new invitation.
3. Make your changes, then click **Save**.

##### Delete an Invitation

To delete an invitation, follow these steps:

1. Navigate to the **Invitations** tab.
2. Select the invitation you want to delete and click the **Trash Can** next to it.

##### Search for an Invitation

To search for a specific invitation, follow these steps:

1. Navigate to the **Invitations** tab.
2. Click the **Search Bar** and type the name of the team tied to the invitation.

### Integrations

Integrations with the following applications simplify configuration steps. This functionality eliminates the need to repeat the same steps in multiple applications.

#### CITE

If enabled, Blueprint can push MSEL information to the CITE application. When the MSEL owner enables CITE integration, additional tabs appear in the Blueprint side panel. The MSEL owner must configure the additional tabs to complete the integration. To enable full CITE integration, the MSEL owner must configure the following tabs:

##### Teams

Use the **Teams** tab to configure CITE settings for teams added to the MSEL. To do this, follow these steps.

First, assign a CITE Team Type to each team.

![CITE Team Type OE](img/citeTeamType.png)

1. Navigate to the **Teams** tab.
2. Select the desired team and click **Edit**.
3. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field              | Data Type     | Description                               | Example                 |
| ------------------ | ------------- | ----------------------------------------- | ----------------------- |
| **Team Email**     | String        | Team's email contact                      | `seicmu@cmu.edu`        |
| **CITE Team Type** | Dropdown Text | Classifies the team within a certain type | Individual Organization |

After you've made all desired configurations, click **Save**.

Next, assign roles to each member of the team. To do this, follow these steps:

![CITE Team Roles OE](img/citeTeamRoles-v2.png)

1. Navigate to the **Teams** tab.
2. Select the desired team, and click it to expand its configurations.
3. In each member's **Type** column, select their CITE team role.

##### CITE Team Roles

The **Type** list shows the team roles defined in CITE. Blueprint gives each member that role in CITE when it pushes the MSEL. CITE comes with these roles:

| Role | Can do in CITE |
| --- | --- |
| **Owner** | View the team, answer, submit the team's score, and manage the team |
| **Submitter** | View the team, answer, and submit the team's score |
| **Contributor** | View the team and answer |
| **Member** | View the team |
| **Official Scorer** | View the current official score and enter the official score |

!!! warning

    A member whose **Type** is **-- None (Member in CITE) --** gets the **Member** role in CITE, which can view the team but not answer. Give every participant who scores a role before pushing: for example, **Submitter** for the team's recorder and **Contributor** for the others.

    People who join a team through an [invitation](#invitations) get the invitation's **CITE Team Role**, which starts at **Member**. Set it to **Contributor** or **Submitter** on invitations for participants who score; a separate invitation for recorders can give them **Submitter**.

##### Scoring Model

The **Scoring Model** tab chooses the scoring model the CITE evaluation is built from when the integrations are pushed. The push needs one: **Push Integrations** stays disabled while the MSEL has neither linked nor authored a scoring model. The **Config** tab summarizes the choice under **CITE** and offers **Open the Scoring Model tab**.

Choose how the MSEL gets its scoring model:

- **Link a CITE scoring model:** choose one of the scoring models already defined in CITE under **CITE Scoring Model**, then click the **Save Changes** icon. The link is saved on the MSEL, like the settings on the **Config** tab. A user with the EditMsels permission or the MSEL `Editor` role can change the link.
- **Author it in Blueprint:** write the scoring model in Blueprint, so the exercise is configured in one place. Pick what to start from under **Start From** and click **Create Scoring Model**. A user with the EditMsels permission or the MSEL `Owner` role can author a model or switch between linking and authoring.

The model can start from a preset, or from a copy of a CITE model. Two presets follow the Department of Defense Cyber Table Top (CTT) assessments, and one the Cybersecurity and Infrastructure Security Agency (CISA) National Cyber Incident Scoring System (NCISS):

| Start From | What it makes |
| --- | --- |
| **Questions by Move** | Discussion questions for each move, answered in comment boxes, then an after-action review on the last move |
| **DoD CTT Mission Impact Assessment** | Mission capability, time to recover, system availability, and data integrity, scored each move |
| **DoD CTT Likelihood Assessment Matrix** | Attack cost plus attack success, with the likelihood matrix beside the scoresheet |
| **CISA NCISS** | The National Cyber Incident Scoring System: eight weighted factors scored from 0 to 100 |
| **Copy a CITE scoring model** | A copy of the chosen CITE scoring model to edit in Blueprint; the CITE scoring model itself is not changed |

The model then opens in the editor on the tab. The left side holds the model's settings, such as **Scoring Model Description**, **Calculation Equation**, the scoring checkboxes, and **Right Side Display**, followed by its **Scoring Categories**. Hover a checkbox, or either **Scoring Model** choice above the editor, for a tooltip that says what it does for a team filling in the scoresheet in CITE. Each category names the moves it is shown in, when **Use Different Scoring Categories by Move Number** is checked, and lists its scoring options or, for a category whose **Scoring Option Selection Type** is **None**, its questions. **Add Category**, **Add Option**, and **Add Question** add rows, and the arrows reorder them. The right side, **What a Team Sees**, previews the scoresheet a team gets; **Preview Move** picks the move to preview. Click **Save** to store the edits or **Discard** to drop them. A warning lists the categories that have no questions or options yet, because they would reach CITE with nothing to answer.

**Replace With** and **Replace Scoring Model** start over from another preset or CITE model; the current categories and options are discarded after a confirmation. Switching back to **Link a CITE scoring model** deletes the model authored in Blueprint, also after a confirmation.

When the integrations are pushed, Blueprint creates the authored scoring model in CITE and builds the evaluation from it. The evaluation keeps its own copy of the scoring model, and the model Blueprint created is removed, so CITE's list of scoring models is unchanged. The **Scoring Model** tab is then read-only until **Remove Integrations**, which deletes the evaluation and its copy of the scoring model. The model authored in Blueprint stays with the MSEL, ready for the next push.

##### Actions

On this tab, the MSEL owner can add [CITE Actions](#glossary) to push from Blueprint. These actions allow team members to customize their response by tracking tasks during the exercise.

![Blueprint CITE Actions OE](img/blueprintCiteActions-v3.png)

##### Add a CITE Action

![Blueprint Add CITE Actions OE](img/blueprintAddCiteActions.png)

To add a CITE Action, follow these steps:

1. Navigate to the **Actions** tab.
2. Click the **+** icon.
3. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field                         | Data Type     | Description                                                      | Example                              |
| ----------------------------- | ------------- | ---------------------------------------------------------------- | ------------------------------------ |
| **Move**                      | Dropdown Text | Select the move to display this action                           | 0 - Hurricane Delta Scene Setter     |
| **Team**                      | Dropdown Text | Select the team this action applies to                           | Conference of State Bank Supervisors |
| **Display Order**             | Integer       | Indicates the order to display this action on the CITE Dashboard | 1                                    |
| **Description of the Action** | String        | Information, details, and characteristics of the action          | Assign users to roles                |

After you've added all desired configurations, click **Save**.

##### Edit a CITE Action

To edit the CITE Action's details, follow these steps:

1. Navigate to the **Actions** tab.
2. Select the action you want to edit and click **Edit** next to it. The system opens the same edit component used when creating a new action.
3. Make your changes, then click **Save**.

##### Delete a CITE Action

To delete a CITE Action, follow these steps:

1. Navigate to the **Actions** tab.
2. Select the action you want to delete and click the **Trash Can** next to it.

##### Filter Actions by Team

To filter CITE Actions by teams, follow these steps:

1. Navigate to the **Actions** tab.
2. On the **Team** dropdown, select the desired team to filter by.

##### Search for an Action

To search for a specific action, follow these steps:

1. Navigate to the **Actions** tab.
2. Click the **Search Bar** and type the name of the desired action.

##### Duties

On this tab, the MSEL owner can add [CITE Roles](#glossary) to push from Blueprint. These roles allow team members to customize their response by tracking their responsibilities during an exercise.

![Blueprint CITE Roles OE](img/blueprintCiteRoles-v3.png)

##### Add a CITE Role

![Blueprint Add CITE Roles OE](img/blueprintAddCiteRoles.png)

To add a CITE role, follow these steps:

1. Navigate to the **Duties** tab.
2. Click the **+** icon.
3. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field    | Data Type     | Description                          | Example                              |
| -------- | ------------- | ------------------------------------ | ------------------------------------ |
| **Name** | String        | Name of the role                     | Team Leader                          |
| **Team** | Dropdown Text | Select the team this role applies to | Conference of State Bank Supervisors |

After you've added all desired configurations, click **Save**.

##### Edit a CITE Role

To edit the CITE Role's details, follow these steps:

1. Navigate to the **Duties** tab.
2. Select the role you want to edit and click **Edit** next to it. The system opens the same edit component used when creating a new role.
3. Make your changes, then click **Save**.

##### Delete a CITE Role

To delete a CITE Role, follow these steps:

1. Navigate to the **Duties** tab.
2. Select the role you want to delete and click the **Trash Can** next to it.

##### Filter Roles by Team

To filter Roles by team, follow these steps:

1. Navigate to the **Duties** tab.
2. On the **Team** dropdown, select the desired team to filter by.

##### Search for a Role

To search for a specific role, follow these steps:

1. Navigate to the **Duties** tab.
2. Click the **Search Bar** and type the name of the desired role.

#### Gallery

If enabled, Blueprint can push MSEL information to the Gallery application. When the MSEL owner enables Gallery integration, additional tabs appear in the Blueprint side panel. The MSEL owner must configure the additional tabs to complete the integration.

To enable full Gallery integration, the MSEL owner should configure the following tabs.

##### Gallery Data Fields

On the **Data Fields** tab, configure additional data fields to push MSEL information to Gallery.

![Blueprint Data Fields Tab OE](img/blueprintDataFields-v5.png)

The MSEL owner should add these fields:

##### Data Format Table

| Field                 | Data Type     | Description                                                               | Example                                       |
| --------------------- | ------------- | ------------------------------------------------------------------------- | --------------------------------------------- |
| **Description**       | String        | Information, details, and characteristics of the event                    | `STARTEX`                                     |
| **Date Posted**       | Datetime      | Posted date of the event                                                  | `1/24/2024, 14:18:27`                         |
| **Delivery Method**   | Dropdown Text | How is the event delivered to participants                                | `Gallery`                                     |
| **Name**              | String        | Name of the event                                                         | `Common Operating Picture 1`                  |
| **From Org**          | Dropdown Text | Select the organization that sends this event                             | `CC News`                                     |
| **To Org**            | Dropdown Text | Select the organization that receives this event                          | `All`                                         |
| **Summary**           | Rich Text     | Complete information and details of the event                             | `A ransomware attack affected Bank XYZ...`    |
| **Card**              | Dropdown Text | Select the Gallery Card to categorize this event                          | `Information Technology Sector`               |
| **Status**            | Dropdown Text | Approval status of the event used on the MSEL                             | `Approved`                                    |
| **Source Type**       | Dropdown Text | Select where the event's details come from                                | `News`                                        |
| **Source Name**       | String        | Add the author of the event                                               | `BBC News`                                    |
| **Move**              | Dropdown Text | Move number that the event is part of                                     | `1`                                           |
| **Group**             | Integer       | Groups events within a move, often executed within the same time range    | `1`                                           |
| **Url**               | String        | Provide a URL if more information is necessary for participants to access | `www.bbcnews.com/ransomware-attack-xyzbank`   |
| **Open in a New Tab** | Boolean       | Use this option to open the URL in a new tab                              | `True`                                        |

After adding data fields, map each one to the appropriate Gallery field by selecting an option from the **Gallery Article Parameter** dropdown when adding or editing the field.

On the Scenario Events tab, a field mapped to the **Status** parameter offers Gallery's article statuses as a dropdown of colors: `Gray`, `Green`, `Yellow`, `Orange`, and `Red`. These are the colors the article's card shows on the Gallery wall. Values from older MSELs that use Gallery's former status names show as the matching color.

##### Gallery Cards

On this tab, the MSEL owner can add [Gallery Cards](#glossary) to push from Blueprint. These are the different cards in the Gallery Wall. You can also find articles related to that card here.

![Blueprint Gallery Cards OE](img/blueprintGalleryCards-v2.png)

##### Add a Gallery Card

![Blueprint Add Gallery Cards OE](img/blueprintAddGalleryCards.png)

To add a Gallery card, follow these steps:

1. Navigate to the **Gallery Cards** tab.
2. Click the **+** icon.
3. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field                | Data Type     | Description                                                   | Example                                |
| -------------------- | ------------- | ------------------------------------------------------------- | -------------------------------------- |
| **Name**             | String        | Name of the Gallery card                                      | Energy Sector                          |
| **Card Description** | String        | Information, details, and characteristics of the Gallery card | The current state of the Energy Sector |
| **Move**             | Dropdown Text | Select the move to display this Gallery card                  | 0                                      |

After you've added all desired configurations, click **Save**.

##### Edit a Gallery Card

To edit a Gallery card, follow these steps:

1. Navigate to the **Gallery Cards** tab.
2. Select the card you want to edit and click **Edit** next to it. The system opens the same edit component used when creating a new card.
3. Make your changes, then click **Save**.

##### Delete a Gallery Card

To delete a Gallery card, follow these steps:

1. Navigate to the **Gallery Cards** tab.
2. Select the card you want to delete and click the **Trash Can** next to it.

##### Search for a Gallery Card

To search for a specific card, follow these steps:

1. Navigate to the **Gallery Cards** tab.
2. Click the **Search Bar** and type the name of the desired card.

#### Player

If enabled, Blueprint pushes MSEL information to the Player application. The system adds additional tabs to the Blueprint side panel, which the MSEL owner will need to configure.

To enable the full Player integration, configure the following tabs.

##### Player Apps

On the [Player Apps](#glossary) tab, the MSEL owner can add configurations to push from Blueprint. These are the different applications accessible from the [Player View](#glossary).

![Player Apps OE](img/blueprintPlayerApps-v3.png)

##### Add a Player App

![Blueprint Add Player App OE](img/blueprintAddPlayerApp-v3.png)

To add a Player app, follow these steps:

1. Navigate to the **Player Apps** tab.
2. Click the **+** icon (**Add Player Application**).
3. Choose **New Player Application**, or pick a template from the menu:
    - Blueprint's own [Player application templates](#player-apps) come first.
    - Player's application templates follow under **From Player**.
4. Fill the fields as necessary following the Data Format Table specifications. When you pick a template, the fields start with the template's values; the MSEL gets its own copy, and the template doesn't change.

##### Data Format Table

| Field                  | Data Type | Description                                          | Example                                         |
| ---------------------- | --------- | ---------------------------------------------------- | ----------------------------------------------- |
| **Name**               | String    | Name of the application                              | Chat                                            |
| **Url**                | String    | URL of the application (required)                    | `{vmUrl}/views/{playerViewId}`                  |
| **Icon Url**           | String    | URL of the application's icon                        | `{galleryUrl}/assets/img/archive-blue.png`      |
| **Embeddable**         | Boolean   | Select whether to embed the app in Player's iFrame   | True                                            |
| **Load in Background** | Boolean   | Select whether the app should load in the background | True                                            |

##### URL Parameters

You can add URL parameters to point to a specific CITE evaluation, Gallery exhibit, Player view, or other content. To do this, include the variables in braces when adding a new application. Consider using the following variables:

- **{citeEvaluationId}:** Add this variable to the URL to point to a specific CITE evaluation.
- **{galleryExhibitId}:** Add this variable to the URL to point to a specific Gallery exhibit.
- **{playerViewId}:** Add this variable to the URL to point to a specific Player view.
- **{casterWorkspaceId}:** Add this variable to the URL to point to the Caster workspace the MSEL deployed.
- **{vmUrl}:** Add this variable to the URL to point to the VM UI, for example `{vmUrl}/views/{playerViewId}`.
- **{blueprintUrl}** and **{blueprintMselId}:** Add these variables to point to Blueprint and the MSEL, for example `{blueprintUrl}/msel/{blueprintMselId}/tasks` for the participants' [Tasks page](#tasks-page).

Blueprint no longer integrates with Steamfitter, so `{steamfitterUrl}` and `{steamfitterScenarioId}` are replaced with nothing. Replace a Player app that pointed at Steamfitter's task page with the Tasks page.

After you've added all desired configurations, click **Save**.

##### Make a Player App a Template

Users with the `ManagePlayerApplications` permission can save a MSEL's Player app as a [Player application template](#player-apps):

1. Navigate to the **Player Apps** tab.
2. Click **Make [app name] a template** next to the app.
3. Change the fields as necessary, then click **Save**.

##### Edit a Player App

To edit a Player app, follow these steps:

1. Navigate to the **Player Apps** tab.
2. Select the app you want to edit and click **Edit** next to it. The system opens the same edit component used when creating a new app.
3. Make your changes, then click **Save**.

##### Delete a Player App

To delete a Player app, follow these steps:

1. Navigate to the **Player Apps** tab.
2. Select the app you want to delete and click the **Trash Can** next to it.

##### Search for a Player App

To search for a specific app, follow these steps:

1. Navigate to the **Player Apps** tab.
2. Click the **Search Bar** and type the name of the desired app.

#### Caster

If enabled, Blueprint deploys the MSEL's virtual machine topology through [Caster](../caster/index.md). On push, Blueprint creates a workspace named `blueprint-{mselId}` in the chosen Caster directory, writes the Player view and team IDs into the workspace as Terraform variables, and plans and applies it. The VMs land in the MSEL's Player view, so the Caster integration requires the Player integration.

##### Choose the Caster Directory

The directory holds the Terraform template to deploy. To choose it, follow these steps:

1. Navigate to the **Info** tab.
2. Under **Applications to Integrate**, check **Player** and **Caster**.
3. In **Directory**, select the Caster directory, listed as *project / directory*.
4. Click **Save Changes**.

The directory list comes from Caster, so the user choosing it needs access to Caster. Without it, Blueprint shows **Caster directories could not be loaded. You need access to Caster to choose one.**

After a push, the **Workspace** row shows the workspace Blueprint created. Click **Open in Caster** to open the Caster project that holds it.

##### Map Teams to the Template

Blueprint writes each Player team's ID to a Terraform variable named after the team: lower case, with spaces turned into underscores. A template that names its team variables differently can still be used by mapping each MSEL team to one of the template's variables.

To map a team, follow these steps:

1. Navigate to the **Teams** tab. The **Topology Team** column shows each team's variable.
2. Click **Edit** next to the team, then select the template variable in **Topology Team**. Select **By team name** to go back to the variable the team's name gives.

Blueprint lists the string variables the template declares, except sensitive ones, ones the template already assigns, and the ones Blueprint writes itself: `view_id`, `user_id`, `username`, and the deprecated `exercise_id`.

The Teams tab warns when a team is mapped to a variable the template no longer declares, and when a template variable has no MSEL team. A variable with no MSEL team and no default in the template fails the Caster plan. If two teams end up with the same variable, the push fails and names the teams.

##### Give Participants the VMs

Participants reach the deployed VMs through the VM UI. Add a [Player app](#add-a-player-app) whose URL uses `{vmUrl}`, for example `{vmUrl}/views/{playerViewId}`. Until the MSEL has one, the **Info** and **Player Apps** tabs warn that participants will not be able to reach the Caster VMs.

#### Push Integrations

After adding all of the MSEL information and performing all necessary configurations, you can push information from enabled integrations to their respective applications.

![Blueprint Push Integrations OE](img/pushIntegrations-v2.png)

To push MSEL information to their respective applications, follow these steps:

1. Navigate to the **Info** tab.
2. Click **Push Integrations**.

When Caster is enabled, Blueprint deploys the topology last, after the other integrations, because the Terraform apply can take a long time.

Pushing starts the exercise's automation: each push is a new deployment, with its own task history and score, and **At event time** tasks start running at their time.

#### Remove Integrations

If desired, the MSEL owner can remove MSEL information after the enabled integrations have pushed it to their respective applications.

![Blueprint Remove Integrations OE](img/removeIntegrations-v2.png)

To remove MSEL information from the applications, follow these steps:

1. Navigate to the **Info** tab.
2. Click **Remove Integrations**.

Removing the integrations cancels the automation tasks that are still waiting or running. Their history stays on the MSEL.

When Caster is enabled, Blueprint destroys the Caster workspace first, while the Player view its VMs belong to still exists. If the destroy fails, Blueprint stops and keeps the other integrations, so **Remove Integrations** can be run again.

## Glossary

This glossary defines key terms and concepts used in the Blueprint application.

**Administrator:** System role that can perform every action in Blueprint, including managing users, roles, groups, and the shared templates in the Administration View.

**`Approver` Role:** Can view and edit the MSEL, but will have the added feature of approving a MSEL.

**Assessor View:** MSEL view used by Evaluators during an exercise to review xAPI evidence and submit competency ratings for teams. Directly accessible via the Assessor View URL on the Config tab.

**Automation Task:** An action Blueprint runs during the exercise, such as a VM command, a Player notification, an email, or an HTTP request. A scenario event can have several, run by hand, at the event's time, or after another task.

**Blueprint**: Web application created to make the development of a MSEL and events easier.

**Caster:** Web application that deploys virtual machine topologies from Terraform templates organized in projects, directories, and workspaces.

**Catalog:** A reusable, named collection of scenario events associated with a specific inject type. Catalogs are defined in Administration → Catalogs and can be pulled into MSELs.

**CITE:** Web application that allows multiple participants from different organizations to evaluate, score, and comment on cyber incidents.

**CITE Action:** Series of steps to guide users on an appropriate course of action during an exercise.

**CITE Team Role:** What a team member can do in CITE: Owner, Submitter, Contributor, Member, or a role a CITE administrator adds. Set in each member's **Type** on the Teams tab and given to them in CITE when the MSEL is pushed. See [CITE Team Roles](#cite-team-roles).

**`CITE` Role:** Provide a set of responsibilities assigned to a user during an exercise.

**Competency:** A work role, task, knowledge, skill, or ability that comes from a competency framework and can be attached to a MSEL, a team, or a scenario event.

**Competency Framework:** A named collection of competencies (for example, NICE Framework) defined in Administration → Competencies and linked to a proficiency scale.

**Content Developer:** System role that can create MSELs, and view, edit, and push integrations for any MSEL.

**Countermeasure:** A MITRE D3FEND technique that the MITRE mappings say counters an ATT&CK technique. Shown under a MSEL's pooled attack techniques as **Countered by**, and suggested first in an event's **Defensive Technique** field.

**Data Fields:** Structured components containing essential information about the event's characteristics, context, and implications.

**`Editor` Role:** Can edit the events assigned to them by the MSEL owner, but not other events. They cannot delete events or create new events.

**Event Dashboard:** Blueprint's homepage. Presents a card for each thing the user can do (Join, Build, Assess, and Facilitate), tailored to the user's permissions.

**Events**: Specific scenario events or messages within the scenario that prompt users to implement designated actions.

**Exercises**: Structured and simulated activity designed to assess, train, or evaluate the capabilities, preparedness, and responses of individuals, teams, or organizations in dealing with various scenarios, especially emergencies or crises.

**`Evaluator` Role:** Rates teams against the MSEL's competencies in the Assessor View.

**`Facilitator` Role:** Runs the exercise on the Facilitator View: starts moves and groups, runs automation tasks, and pauses automation.

**Facilitator View:** MSEL view used by Facilitators during an exercise to start moves and groups and to run and follow the automation tasks. Directly accessible at `/facilitate/?msel={mselId}`.

**Gallery:** Web application where participants receive incident information.

**Gallery Card:** The Gallery wall displays Gallery cards. Each Gallery card represents an article category. Cards show a background color based on the most recent article's status and the number of unread articles. Content developers define cards within each Gallery collection.

**Group:** A named collection of users defined in Administration → Groups. Used for bulk permission management.

**Inject Type:** A named template describing the structure and data fields for a category of scenario events. Defined in Administration → Inject Types.

**Move Editor:** Can edit moves on the MSEL, as well as increment them during an exercise.

**Moves:** A defined period of time during an exercise, where exercise organizers distribute a series of events for users to discuss and assess current incident severity.

**MSEL:** (Master Scenario Events List) provides a timeline for all expected events, affiliated users and organizations during an exercise.

**MSEL Playbook:** A printable, paginated view of a MSEL's scenario events intended for use by exercise controllers.

**Organizations:** Entities within an exercise with defined roles, responsibilities, and functions.

**`Owner` Role:** Owner of the MSEL, can view and edit as well as perform all functionality that the MSEL provides (e.g., Add Teams, Add Integrations, Events).

**Player:** Centralized web interface where participants, teams, and administrators go to engage in a cyber event.

**Player Apps:** List of applications accessible from the same Player view.

**Player View:** These are the settings associated with building a view. You can edit, clone, and delete a view.

**Proficiency Scale:** A reusable, named set of performance levels (for example, Novice, Intermediate, Advanced, Expert) attached to a competency framework.

**System Defined Data Fields:** Added by default in MSEL creation, since data fields under this category are essential for MSEL features to work.

**Tasks Page:** The page where participants run the automation tasks marked for them and see the exercise's score, at `/msel/{mselId}/tasks`.

**Technique Framework:** A definition of a framework such as MITRE ATT&CK, MITRE ATLAS, MITRE CAPEC, or MITRE D3FEND, and the releases imported with it, in Administration → Technique Frameworks. Blueprint ships no definitions. A MSEL pins one release of each framework domain it uses, and scenario events name them in **Attack Technique** and **Defensive Technique** data fields.

**User Defined Data Fields:** The user adds on an as-needed basis.

**`Viewer` Role:** Can view the MSEL, but can't do any edits to it.
