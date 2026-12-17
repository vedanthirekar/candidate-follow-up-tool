# What to build next, and what others can reuse

## What to build next

Today the tool tells the office manager who needs follow-up and makes one file for each hiring manager. Writing
the emails and attaching the files is still done by hand.

The next step is to take that job off them as well:

- **Work through the AI assistant they already use.** They could simply say *"run this week's report and draft
  the emails to the hiring managers."* The assistant runs the same report and saves one email draft for each manager,
  with that manager's file attached, in their own Gmail or Outlook.
- **A simple Gmail option for those without an assistant.** They sign in to Google once, and the drafts appear in
  their inbox.
- **Nothing is sent automatically.** The office manager reads each draft and sends it.
- **The rules don't change.** Who needs follow-up is still decided by the same fixed rules, never by the AI.

Before building it we need:
- each hiring manager's email address;
- the client's agreement that candidate details will pass through their email and AI tools.

## What can be reused for other customers

Almost everything. Reading the export, spotting problems in the data, deciding who needs follow-up, and making the
Excel files work the same way for any company.

What changes from one customer to the next is a short settings file:
- what their columns are called;
- which statuses mean "finished";
- how many days count as overdue.

Setting up a new customer means filling in those settings and testing on a sample of their export, with no new
programming. The one exception is a company whose hiring stages work very differently. We could make those stages
a setting too, so that every customer is set up the same way.
