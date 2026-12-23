# ![CITE Logo](../assets/cite-logo.png) **CITE:** Evaluating Threats

## Demo Video

Watch a 4-minute demonstration of how you use CITE.

<video class="demo-video" controls preload="metadata" poster="../assets/videos/cite/poster.jpg">
  <source src="https://github.com/cmu-sei/crucible/releases/download/demo-videos/crucible-cite.mp4" type="video/mp4">
  <track kind="captions" src="../assets/videos/cite/crucible-cite.vtt" srclang="en" label="English">
</video>

If the video doesn't play in your browser, [download the CITE demo video](https://github.com/cmu-sei/crucible/releases/download/demo-videos/crucible-cite.mp4).

<!-- demo-video-versions: cite -->

## Overview

[**CITE**](#glossary) integrates with the Crucible Framework and allows multiple participants from different organizations to evaluate, score, and comment on cyber incidents. CITE compares a user's score to their organization's score, group average scores, and the official exercise score. Participants submit a score for each [move](#glossary) as the exercise progresses, and they can recall each historical score for reference at any time.

In the CITE User Interface, there are two major functional sections:

- [CITE Dashboard](#glossary): The dashboard shows exercise details like date and time, incident summary, a suggested list of [actions](#glossary) for participants to consider taking, and suggested participant [roles](#glossary).
- [CITE Scoresheet](#glossary): The scoresheet compares participant scores to organization scores, group average scores, and the official score.

For installation, refer to these GitHub repositories.

- [CITE UI Repository](https://github.com/cmu-sei/CITE.Ui)
- [CITE API Repository](https://github.com/cmu-sei/CITE.Api)

## Configuration

Configure and deploy CITE using the [CITE Helm Chart](https://github.com/cmu-sei/helm-charts/tree/main/charts/cite). The Helm Chart README provides detailed instructions for all deployment settings.

### Classification Banner

CITE UI supports an optional, customizable classification banner that displays persistently at the top of the application. The banner can show classification labels (such as "UNCLASSIFIED" or "SECRET"), maintenance messages, or any other persistent notification. Configure the banner through `HeaderBarSettings` in the Helm chart. See the [Classification Banner](https://github.com/cmu-sei/helm-charts/tree/main/charts/cite#classification-banner) section of the CITE Helm Chart README for configuration details.

![Example classification banner with an example message](img/cite-classification-banner-example.png)

## Permissions and Roles

CITE grants access at three levels: a *system role* that applies to every evaluation, an *evaluation role* that applies to one evaluation, and a *team role* that applies to one team.

CITE comes with these system roles:

- **Administrator:** Can perform every action, including managing users, roles, groups, and team types.
- **Content Developer:** Can create, view, edit, and manage any scoring model or evaluation, and advance moves and observe teams in any evaluation.
- **Observer:** Can view every scoring model and evaluation, but can't change anything.

CITE comes with these evaluation roles:

| Role | Can do in the evaluation |
| --- | --- |
| **Owner** | Perform every action on the evaluation in administration |
| **Editor** | View and edit the evaluation in administration |
| **Viewer** | View the evaluation in administration |
| **Facilitator** | Observe all teams and advance moves |
| **Advancer** | Advance moves |
| **Observer** | View all teams, read-only, up to the current move |
| **Member** | View the evaluation, read-only, up to the current move |

CITE comes with these team roles:

| Role | Can do on the team |
| --- | --- |
| **Owner** | View the team, answer, submit the team's score, and manage the team |
| **Submitter** | View the team, answer, and submit the team's score |
| **Contributor** | View the team and answer |
| **Member** | View the team |
| **Official Scorer** | View the team, view the current official score, and enter the official score |

Every team role can see the official score for earlier moves. Among team roles, only the **Official Scorer** sees the current move's official score and can enter the official score. Users who can observe the evaluation (the **Owner**, **Facilitator**, and **Observer** evaluation roles, and the **Content Developer** and **Administrator** system roles) also see it. Most participants hold the **Contributor** role, and one or two per team hold **Submitter** so they can submit the team's score. Owners and Submitters can also add suggested actions and duties to the CITE Dashboard.

An administrator can add more system roles. The evaluation and team roles are fixed. When Blueprint pushes a MSEL, it assigns the evaluation roles from each contributor's **CITE Role** and the team roles from each team member's **Type**.

Refer to the [Actions to Consider](#actions-to-consider) section for more information.

## Administrator Guide

CITE administrators use the Administration View to manage users and configure evaluations, scoring models, scoring categories, actions, roles, and team types.

### Administration View

Across the Crucible exercise applications, the **Administration View** is where privileged users configure the platform and control access. It includes user and team management, role and permission assignment, and setup and maintenance of app-specific templates and content. The Administration View is where admins prepare and manage the environment so events run smoothly for participants.

Accessing the Administration View is the same in all Crucible exercise applications: expand the dropdown next to your username in the top-right corner and select **Administration**.

![The Administration dropdown in the top right-corner](img/crucible-administration.png)


#### Evaluations

The following image shows the Evaluations Administration Page. Here, administrators can add, edit, upload, download, copy, and delete [evaluations](#glossary).

![Evaluations Admin OE](img/EvaluationsAdmin-v4.png)

##### Add an Evaluation

If the exercise administrator grants the appropriate permissions, follow these steps to add an Evaluation.

![Add Evaluation OE](img/AddEvaluation-v5.png)

1. Under the Evaluation Administration View, click **+**.
2. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field                      | Data Type     | Description                                                           | Example                                                    |
| -------------------------- | ------------- | --------------------------------------------------------------------- | ---------------------------------------------------------- |
| **Evaluation Description** | String        | Details, characteristics and information of the evaluation            | `NCISS Demonstration`                                      |
| **Scoring Model**          | Dropdown Text | Scoring model to use in the evaluation                                | `CISA NCISS`                                               |
| **Evaluation Status**      | Dropdown Text | Status of the evaluation after configuration                          | `Active`                                                   |
| **Gallery Exhibit ID**     | GUID          | ID of the Gallery exhibit, if using Gallery during an exercise        | `81a623e3-faeb-4a56-8b4d-0d42f90b6829`                     |
| **Current Move**           | Integer       | Current move of the evaluation                                        | `0`                                                        |
| **Situation Date/Time**    | Datetime      | Evaluation situation date/time                                        | `1/23/2024, 14:22:40`                                      |
| **Situation Description**  | Rich Text     | Additional details, characteristics and information of the evaluation | `Ransomware attackers compromised the agency's network...` |

Select **Hide individual names from observers** to keep observers from seeing who answered or commented. The setting is off by default, and you can change it at any time, including after the evaluation starts. With it on, an observer or facilitator who isn't on a team sees that team's responses and comments, but not its members' own scores. CITE signs each of those comments **Team member**. The evaluation's owners, users whose system role can view all evaluations (including the default system Observer role), and the team's own members still see the names. Team rosters, duties, and roles stay visible, and the official score keeps its names.

To save these settings, click **Save**.

##### Edit an Evaluation

To edit an evaluation, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Evaluations** tab.
3. Select the evaluation to edit and click **Edit** next to it. The system opens the same edit component used when creating a new evaluation.
4. After making all necessary edits, click **Save**.

##### Delete an Evaluation

To delete an evaluation, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Evaluations** tab.
3. Select the evaluation to delete and click the **Trash Can** next to the evaluation.

##### Upload an Evaluation

To upload an evaluation, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Evaluations** tab.
3. Click the **Up Arrow** next to the **+**.
4. Select the evaluation JSON file to upload.

##### Download an Evaluation

To download an evaluation, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Evaluations** tab.
3. Click the **Down Arrow** next to the evaluation to download.
4. Look for the JSON file in your Downloads folder.

##### Copy an Evaluation

To copy an evaluation, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Evaluations** tab.
3. Click **Copy** next to the evaluation to copy.
4. Look for the evaluation name with the user's name.

##### Configure an Evaluation

To configure an evaluation to use for an exercise, administrators will need to add moves and teams to the evaluation. To do this, follow these steps:

![Configure Evaluation OE](img/ConfigureEvaluations-v2.png)

#### Moves

![Moves OE](img/moves-v3.png)

1. Click **+** on the Moves section.
2. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field                     | Data Type | Description                                                     | Example                                 |
| ------------------------- | --------- | --------------------------------------------------------------- | --------------------------------------- |
| **Move Number**           | Integer   | Move number to add                                              | `0`                                     |
| **Move Description**      | String    | Details, characteristics and information of the move            | `The exercise will begin at 0900 EST`   |
| **Situation Date/Time**   | Datetime  | Situation date/time for the move                                | `1/23/2024, 14:30:21`                   |
| **Situation Description** | Rich Text | Additional details, characteristics and information of the move | `The objectives of the exercise are...` |

To save these settings, click **Save**.

##### Edit a Move

To edit a move, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Evaluations** tab.
3. Select the evaluation to edit and click the **Moves** tab.
4. Select the move to edit and click **Edit** next to it. The system opens the same edit component used when creating a new move.
5. After making all necessary edits, click **Save**.

##### Delete a Move

To delete a move, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Evaluations** tab.
3. Select the evaluation to edit and click the **Moves** tab.
4. Select the move to delete and click the **Trash Can** next to the move.

#### Teams

![Teams OE](img/teams-v3.png)

1. Click **+** on the Teams section.
2. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field               | Data Type     | Description                                                    | Example                    |
| ------------------- | ------------- | -------------------------------------------------------------- | -------------------------- |
| **Name**            | String        | Name for the team                                              | Carnegie Mellon University |
| **Short Name**      | String        | Short name for the team, such as an acronym                    | CMU                        |
| **Team Type**       | Dropdown Text | Select the type that applies to the team                       | Individual Organization    |
| **Hide Scoresheet** | Boolean       | Select whether to hide CITE Scoresheet from that specific team | False                      |

To save these settings, click **Save**.

##### Edit a Team

To edit a team, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Evaluations** tab.
3. Select the evaluation to edit and click the **Teams** tab.
4. Select the team to edit and click **Edit** next to it. The system opens the same edit component used when creating a new team.
5. After making all necessary edits, click **Save**.

##### Delete a Team

To delete a team, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Evaluations** tab.
3. Select the evaluation to edit and click the **Teams** tab.
4. Select the team to delete and click the **Trash Can** next to the team.

#### Observers

To assign the [Observer Role](#glossary) to a user:

1. Under **Evaluation Users**, search for the desired user.
2. After you find the user, click **Add**.

To remove the Observer Role from a user:

1. Under **Observers**, search for the desired user.
2. After you find the user, click **Remove**.

#### Scoring Models

The following image shows the [Scoring Models](#glossary) Administration Page. Here, administrators can add, edit, copy, download, upload, and delete scoring models.

![Scoring Models Admin OE](img/scoringModelsAdmin-v3.png)

##### Add a Scoring Model

If the exercise administrator grants the appropriate permissions, follow these steps to add a Scoring Model.

![Add Scoring Model OE](img/addScoringModel-v4.png)

1. Under the Scoring Model Administration View, click **+**.
2. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field                                         | Data Type     | Description                                                                        | Example               |
| --------------------------------------------- | ------------- | ---------------------------------------------------------------------------------- | --------------------- |
| **Scoring Model Description**                 | String        | Details, characteristics and information of the scoring model                      | `NCISS Scoring Model` |
| **Scoring Model Status**                      | Dropdown Text | Status of the scoring model after configuration                                    | `Active`              |
| **Calculation Equation**                      | Varchar       | Equation used to evaluate participant scores                                       | `{sum}`               |
| **Use Individual User Scoring**               | Boolean       | Select this option to display the User score                                       | `False`               |
| **Use Team Scoring**                          | Boolean       | Select this option to display the Team score                                       | `True`                |
| **Use Official Scoring**                      | Boolean       | Select this option to display the Official score                                   | `False`               |
| **Use Team Average Scoring**                  | Boolean       | Select this option to display the Team Average score                               | `False`               |
| **Use Type Average Scoring**                  | Boolean       | Select this option to display the Type Average score                               | `False`               |
| **Use Submit**                                | Boolean       | Setting to add Submit button to CITE Scoresheet                                    | `False`               |
| **Hide Scores on Scoresheet**                 | Boolean       | Don't show scores on Scoresheet                                                    | `True`                |
| **Display Comments as Textboxes**             | Boolean       | Provide a larger textbox on Scoresheet for lengthy responses                       | `True`                |
| **Display Scoring Categories by Move Number** | Boolean       | Display different sets of scoring categories per move, instead of all at once      | `True`                |
| **Show Past Situation Descriptions**          | Boolean       | Display situation descriptions from past moves in a list format                    | `True`                |
| **Right Side Display**                        | Dropdown Text | Select what to display (Score Summary, Scoresheet, HTML Block, Embedded Url, None) | `Scoresheet`          |
| **Severity Levels**                           | List          | The levels that scores fall in; see [Severity Levels](#severity-levels)            | `Customize Levels`    |

To save these settings, click **Save**.

When adding a Scoring Model, an administrator adds a defined equation to calculate the submission score from the category scores, which can contain the following variables:

- **{average}:** The average value of the Scoring Categories.
- **{sum}:** The sum of the Scoring Categories.
- **{count}:** The count of the Scoring Categories.
- **{minPossible}:** The minimum possible value of the submission.
- **{maxPossible}:** The maximum possible value of the submission.

Aside from these variables, use **>** to set clipping values for the equation.

- **Example:** 100 > equation > 20 will constrain the value of the submission between 100 and 20.

##### Severity Levels

Severity levels are the bands the Score Summary and the Scoresheet place a score in, such as **Level 4 - Severe**. A score falls in the level with the highest **Minimum Score** at or below it, so the levels never overlap or leave gaps. A score below every minimum falls in the lowest level. The lowest level is Level 0.

A new scoring model uses the default levels from the CISA National Cyber Incident Scoring System: Baseline (0), Low (35), Medium (50), High (65), Severe (75), and Emergency (90).

To change the levels:

1. In the scoring model's edit dialog, under **Severity Levels**, click **Customize Levels**. The default levels appear as editable rows.
2. For each level, set the **Name**, **Minimum Score**, **Color**, and **Description**. The Score Summary shows the description under the level's name, and the color on the level's badge and the Scoresheet's score.
3. Click **Add Level** to add a level, or the trash icon to remove one. Each level needs a different **Minimum Score**.
4. Click **Save**.

To go back to the default levels, click **Use Default Levels**, then click **Save**.

Copying a scoring model, creating an evaluation from it, and downloading or uploading it keep its severity levels.

##### Edit a Scoring Model

To edit a scoring model, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Scoring Models** tab.
3. Select the scoring model to edit and click **Edit** next to it. The system opens the same edit component used when creating a new scoring model.
4. After making all necessary edits, click **Save**.

##### Upload a Scoring Model

To upload a scoring model, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Scoring Models** tab.
3. Click the **Up Arrow** next to the **+**.
4. Select the scoring model JSON file to upload.

##### Download a Scoring Model

To download a scoring model, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Scoring Models** tab.
3. Click the **Down Arrow** next to the scoring model to download.
4. Look for the JSON file in your Downloads folder.

##### Copy a Scoring Model

To copy a scoring model, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Scoring Models** tab.
3. Click **Copy** next to the scoring model to copy.
4. Look for the scoring model name with the user's name.

##### Delete a Scoring Model

To delete a scoring model, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Scoring Models** tab.
3. Select the scoring model to delete and click the **Trash Can** next to the scoring model.

#### Scoring Categories

To configure a Scoring Model to use for an exercise, administrators will need to add [Scoring Categories](#glossary).

Within a Scoring Model, an administrator can add one or more Scoring Categories. To do this, follow these steps:

![Configure Scoring Model OE](img/configureScoringModel.png)

##### Add Scoring Category

![Scoring Categories OE](img/scoringCategories-v3.png)

1. Click **+** on the Scoring Categories section.
2. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field                             | Data Type     | Description                                                                                      | Example            |
| --------------------------------- | ------------- | ------------------------------------------------------------------------------------------------ | ------------------ |
| **Scoring Category Description**  | String        | Details, characteristics and information of the scoring category                                 | Information Impact |
| **Display Order**                 | Integer       | Scoring category display order on CITE Scoresheet                                                | 1                  |
| **First Move to Display**         | Integer       | Move number where the scoring category first appears                                             | 1                  |
| **Last Move to Display**          | Integer       | Move number where the scoring category appears for the final time                                | 1                  |
| **Calculation Equation**          | Varchar       | Equation used to evaluate participant's scores                                                   | {sum}              |
| **Calculation Weight**            | Integer       | Weight of the score compared to other categories                                                 | 1                  |
| **Scoring Option Selection Type** | Dropdown Text | Determine whether the scoring checkboxes show Single, Multiple, or None options                  | Single             |
| **Modifier Selection Required**   | Boolean       | Select this option to require modifiers that supply alternate values                             | True               |

To save these settings, click **Save**.

A Scoring Category may have zero or more required or optional [Modifiers](#glossary). If there is no optional Modifier, the Scoring Category calculation uses a default value of 1.0.

Additionally, a Scoring Category has an admin defined equation to calculate the submission score from the category scores and can contain the following variables:

- **{sum}:** The sum of the selected Scoring Option values.
- **{count}:** The count of the selected Scoring Option values.
- **{min}:** The minimum of the selected Scoring Option values.
- **{max}:** The maximum of the selected Scoring Option values.
- **{modifier}:** The selected modifier value, which defaults to 1.

Last but not least, a Scoring Category has a weight by which to multiply the score obtained from the entered equation.

##### Edit a Scoring Category

To edit a scoring category, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Scoring Models** tab.
3. Select the scoring model to edit and click the **Scoring Categories** tab.
4. Select the scoring category to edit and click **Edit** next to it. The system opens the same edit component used when creating a new scoring category.
5. After making all necessary edits, click **Save**.

##### Delete a Scoring Category

To delete a scoring category, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Scoring Models** tab.
3. Select the scoring model to edit and click the **Scoring Categories** tab.
4. Select the scoring category to delete and click the **Trash Can** next to the scoring category.

#### Scoring Options

Within a Scoring Category, an administrator can add one or more [Scoring Options](#glossary). To do this, follow these steps:

##### Add Scoring Options

![Scoring Options OE](img/scoringOptions.png)

1. Click **+** on the Scoring Options section.
2. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field                          | Data Type | Description                                                         | Example   |
| ------------------------------ | --------- | ------------------------------------------------------------------- | --------- |
| **Scoring Option Description** | String    | Details, characteristics and information of the scoring option      | No Impact |
| **Display Order**              | Integer   | Scoring option display order on CITE Scoresheet                     | 1         |
| **Value**                      | Integer   | The scoring option's value for participant score                    | 0         |
| **Is a Modifier**              | Boolean   | Select this option to treat the scoring option as a modifier        | True      |

To save these settings, click **Save**.

##### Edit a Scoring Option

To edit a scoring option, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Scoring Models** tab.
3. Select the scoring model to edit and click the **Scoring Categories** tab.
4. Select the scoring category to edit and click the **Scoring Options** tab.
5. Select the scoring option to edit and click **Edit** next to it. The system opens the same edit component used when creating a new scoring option.
6. After making all necessary edits, click **Save**.

##### Delete a Scoring Option

To delete a scoring option, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Scoring Models** tab.
3. Select the scoring model to edit and click the **Scoring Categories** tab.
4. Select the scoring category to edit and click the **Scoring Options** tab.
5. Select the scoring option to delete and click the **Trash Can** next to the scoring option.

#### Actions

The following image shows the Actions Administration Page. Here, administrators can add, edit, and delete actions.

However, users who can submit scores on behalf of their team can also add suggested actions to the CITE Dashboard. The use of actions allows team members to customize their response by tracking tasks during the exercise. The system keeps these actions internal to the team and hides them from other participants.

![Actions Admin OE](img/actionsAdmin-v2.png)

##### Add an Action

If the exercise administrator grants the appropriate permissions, follow these steps to add an Action.

![Add Action OE](img/addAction-v3.png)

1. Under the Actions Administration View, click the **Move** dropdown and select the desired move.
2. Click the **Team** dropdown and select the desired team.
3. Click **+** to add an Action.
4. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field                  | Data Type | Description                                            | Example       |
| ---------------------- | --------- | ------------------------------------------------------ | ------------- |
| **Action Description** | String    | Details, characteristics and information of the action | Time to Score |

To save these settings, click **Save**.

##### Edit an Action

To edit an action, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Actions** tab.
3. Select the action to edit and click **Edit** next to it. The system opens the same edit component used when creating a new action.
4. After making all necessary edits, click **Save**.

##### Delete an Action

To delete an action, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Action** tab.
3. Select the action to delete and click the **Trash Can** next to the action.

#### Roles

The following image shows the Roles Administration Page. Here, administrators can add, edit, and delete roles.

However, users who can submit scores on behalf of their team can also add participant roles to the CITE Dashboard. The use of roles allows team members to customize their response by tracking their responsibilities during an exercise. These roles remain internal to the team and stay hidden from other participants.

![Roles Admin OE](img/rolesAdmin-v2.png)

##### Add a Role

If the exercise administrator grants the appropriate permissions, follow these steps to add a Role:

![Add Role OE](img/addRole-v3.png)

1. Under the Roles Administration View, click the **Team** dropdown and select the desired team.
2. Click **+** to add a Role.
3. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field         | Data Type | Description      | Example   |
| ------------- | --------- | ---------------- | --------- |
| **Role Name** | String    | Name of the role | Team Lead |

To save these settings, click **Save**.

##### Edit a Role

To edit a role, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Roles** tab.
3. Select the role to edit and click **Edit** next to it. The system opens the same edit component used when creating a new role.
4. After making all necessary edits, click **Save**.

##### Delete a Role

To delete a role, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Roles** tab.
3. Select the role to delete and click the **Trash Can** next to the role.

#### Submissions

The following image shows the Submissions Administration Page. Here, administrators can keep track of all score [submissions](#glossary) provided by the different teams during an exercise. This allows administrators to compare their scores with the official score, as well as keep track of which teams are on a good track and which are not.

Additional functionalities include copying the entire score, as well as deleting a score submitted by a team.

![Submissions Admin OE](img/submissionsAdmin-v2.png)

#### Team Types

The following image shows the [Team Types](#glossary) Administration Page. Here, administrators can create different types of teams to use during an exercise. This allows administrators to classify the different teams on the platform based on common characteristics and/or organizations.

![Team Types Admin OE](img/teamTypesAdmin.png)

##### Add a Team Type

If the exercise administrator grants the appropriate permissions, follow these steps to add a Team Type:

![Add Team Type OE](img/addTeamType.png)

1. Under the Team Type Administration View, click **+**.
2. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field                          | Data Type | Description                                                           | Example                 |
| ------------------------------ | --------- | --------------------------------------------------------------------- | ----------------------- |
| **Name**                       | String    | Name of the team type                                                 | Individual Organization |
| **Official Score Contributor** | Boolean   | Select this option for teams that contribute to CITE's official score | True                    |
| **Show Team Type Average**     | Boolean   | Select this option to make the score average available to the team    | True                    |

To save these settings, click **Save**.

##### Edit a Team Type

To edit a team type, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Team Types** tab.
3. Select the team type to edit and click **Edit** next to it. The system opens the same edit component used when creating a new team type.
4. After making all necessary edits, click **Save**.

##### Delete a Team Type

To delete a team type, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Team Types** tab.
3. Select the team type to delete and click the **Trash Can** next to the team type.

#### Users

The following image shows the Users Administration page. Here, administrators can add and delete users, and set each user's system role in the **Role** column: **Administrator**, **Content Developer**, **Observer**, or a custom role. See [Permissions and Roles](#permissions-and-roles) for what each role can do. Evaluation and team roles are set on the evaluation, not here.

![Users Admin OE](img/usersAdmin-v2.png)

##### Add a User

If the exercise administrator grants the appropriate permissions, follow these steps to add a user:

![Add User OE](img/addUser-v2.png)

1. Under the Users Administration View, click **+**.
2. Fill the fields as necessary following the Data Format Table specifications.

##### Data Format Table

| Field         | Data Type | Description                        | Example                              |
| ------------- | --------- | ---------------------------------- | ------------------------------------ |
| **User ID**   | GUID      | User ID that identifies the user   | 81a623e3-faeb-4a56-8b4d-0d42f90b6829 |
| **User Name** | string    | User name that identifies the user | user-1                               |

To save these settings, click **Save** and select the desired permissions to assign by checking the boxes next to the user.

##### Delete a User

To delete a user, follow these steps:

1. Click the **Gear** icon.
2. Navigate to the **Users** tab.
3. Select the users to delete and click the **Trash Can** next to the user.

## User Guide

Participants use the CITE Dashboard and Scoresheet to evaluate and score incidents during an exercise.

### Moves

In CITE, a move is a defined exercise period. During that period the system distributes events for users to discuss and assess the current incident severity.

When in Dashboard view, users have two options for interacting with moves:

- **Displayed Move:** Move currently shown on the screen. Here, users can see responses to previous moves and scores, but they cannot edit a response.
- **Current Move:** Move that is currently active. In some cases the Displayed Move and the Current Move match. Here, users can edit the category of the move.

### CITE Landing Page

The CITE landing page provides a central approach to recompiling all evaluations that the user is a participant on into a single display.

![CITE Landing Page OE](img/citeLandingPage-v2.png)

#### Search for an Evaluation

To search for an evaluation, follow these steps:

1. Navigate to CITE's landing page.
2. Click the Search Bar and add the name of the evaluation.

### CITE Dashboard

The CITE Dashboard shows exercise details like date and time, incident summary, a suggested list of actions for participants to consider taking, and suggested participant roles.

<!-- TODO: Replace screenshot with version without numbered callout markers -->
![CITE Dashboard OE](img/CITE-Dashboard-v3.png)

#### Active Events & Moves

The name of the active event and the move number currently displayed.

If the evaluation has **Show Advance Button** selected and the user can advance moves (the **Owner**, **Facilitator**, or **Advancer** evaluation role, or the **Content Developer** or **Administrator** system role), the **Advance Move** button appears on the current move. This enables the user to advance CITE's current move, and go back and forth between moves using the arrows.

![CITE Advance Move OE](img/advanceMoveButton.png)

#### Situation Date & Time

The date and time of the situation displayed.

#### Situation Description

Short description of the event. This section allows for the use of HTML elements, useful when receiving MSEL information from Blueprint.

#### Actions to Consider

Users can see the different actions necessary to execute during the exercise. These actions are for everyone on the team and are "per move", changing at each move of the exercise.

These actions guide users on an appropriate course of action during an exercise. However, these actions are not connected to the scoresheet.

#### Roles

The roles give each team member a clear understanding of their responsibilities during the exercise. Roles are customizable per team, and the team members decide what role to assign to each user.

#### Score Summary

Displays the displayed move's scores under the severity level each falls in, using the scoring model's [severity levels](#severity-levels). A highlight marks the level holding the score shown on the Scoresheet. Here, scores are always visible.

#### Team Selection

This feature enables a user who is part of a team, as well as an observer, to toggle back and forth between teams. When assigned an observer role, the user can see other teams' progress during the exercise, as well as participate on their own team.

When the evaluation hides individual names from observers, another team's responses show the observer only the team, not who answered. Comments show **Team member** instead of a name, and the members' own scores don't appear. On their own team, an observer still sees their teammates' names.

#### CITE Report Toggle

This feature redirects users to a printable version of the CITE report that recollects all user responses throughout the exercise.

Refer to the [CITE Report](#cite-report) section for more information.

#### Dashboard & Scoresheet Toggle

By using this icon, users can toggle between the CITE Dashboard and the CITE Scoresheet.

### CITE Scoresheet

The CITE Scoresheet compares participant scores to organization scores, group average scores, and the official score.

<!-- TODO: Replace screenshot with version without numbered callout markers -->
![CITE Scoresheet OE](img/CITE-Scoresheet-v3.png)

#### Event Name

The name of the current event.

#### Displayed Move

The move currently displayed on the screen. Clicking < displays previous moves. Clicking > displays the current move. Using Displayed Move, users can see responses to previous moves and scores, but the user cannot edit a previous response.

#### Scoring Features

- **User:** This is the participant's personal score for their reference only. The user score will also appear under the Score Summary range.
- **Team:** Toggling the Team icon displays how the team scored this move so far. This is the score that the team collaborates on and submits for the current move. This score compares to the official score. The Team score appears under the Score Summary range.
- **Team Avg:** The average for all of the users on the team. The Team Avg appears under the Score Summary range for all moves except the current move.
- **Group Avg:** The average for all of the teams in the user's group. Group Avg appears under the Score Summary range for all moves except the current move.
- **Official:** The potential score; that is, how the incident would score in a real-life scenario. Official score appears under the Score Summary range for all moves except the current move.
- **Submit:** Submits the score, indicating that the user scored the current move. Click Yes or No. If the user clicks Yes but changes their mind, click Reopen to edit the scoring.
- **Clear:** Clears any selections the user has checked but does not clear comments entered. Selecting Clear returns to a score of 0.00.
- **Preset:** Sets the user's selections to the previous move score to use as a starting point for the current move.

#### Categories and Options

Categories are individually scored based upon the current move situation. For each category, select one or more relevant options. Selecting options assigns points to each category, which compile to create the move score as defined by the [scoring model](#glossary).

#### Add, Edit, and Delete a Comment

When scoring a move, the user can attach a comment (or multiple comments) to a category.

- To add a comment, click ![Comment OE](img/comment.png). Enter the comment and click Save.
- To edit an existing comment, click ![Edit OE](img/edit.png). Make any changes, then click Save.
- To delete an existing comment, click ![Trash OE](img/trash.png). Click **Delete** to delete the comment.

When finished scoring the categories and adding comments, click Submit to submit the scores.

#### Score Summary

The Score Summary panel displays the displayed move's scores under the severity level each falls in, keeping the data visible at all times. The levels come from the scoring model; see [Severity Levels](#severity-levels).

#### Team Selection

This feature enables a user who is part of a team, as well as an observer, to toggle back and forth between teams. When the administrator assigns an observer role, the user can see other teams' progress during the exercise as well as participate on their own team.

#### CITE Report Toggle

This feature redirects users to a printable version of the CITE report that recollects all user responses throughout the exercise.

Refer to the [CITE Report](#cite-report) section for more information.

#### Dashboard & Scoresheet Toggle

By using this icon, users can toggle between the CITE Dashboard and the CITE Scoresheet.

### CITE Report

The [CITE Report](#glossary) recollects all user responses into a single printable page. Users can reference this for their records, and exercise administrators can obtain valuable exercise insights from it.

The following image shows the CITE Report. Here, users can view and/or print their own copy.

![CITE Report OE](img/CITE-Report.png)

## Glossary

This glossary defines key terms and concepts used in the CITE application.

**Actions**: Series of steps to guide users on an appropriate course of action during an exercise.

**CITE**: Web application that allows multiple participants from different organizations to evaluate, score, and comment on cyber incidents.

**CITE Dashboard**: Shows exercise details.

**CITE Report**: Recollects all user responses into a single printable page version for users to reference or keep for their records.

**CITE Scoresheet**: Compares participant scores to organizations scores, group average scores, and the official score.

**Evaluation**: Defines the scoring model used, as well as the moves and teams who will participate in the exercise.

**Modifiers**: If enabled, the Scoring Category score will use this value in calculations, either to add, subtract, multiply and/or divide within the equation.

**Moves**: A defined period of time during an exercise in which a series of events occur for users to discuss and assess the current incident severity.

**Observer Role**: Individuals who impartially and objectively monitor teams during an exercise.

**Roles**: Provide a set of responsibilities assigned to a user during an exercise.

**Scoring Category**: Has a defined equation used to calculate the submission score from the category scores. Additionally, the category has a weight by which to multiply the score obtained.

**Scoring Model**: Tool used to assign a comparative value, takes into account the totality of the data points, their relative weights, and the scores for each of their range values.

**Scoring Options**: Has a preset value for calculating the submission score for a given Scoring Category.

**Submission**: Act of providing a score or response for an evaluation in relation to an incident presented during the current move.

**Team Types**: Types of teams available to assign to different teams with similar characteristics during an exercise.
