"""Kivy entry point for the household budget app."""

from datetime import date
from decimal import Decimal

from kivy.app import App
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from budget_app.balances import calculate_balances
from budget_app.rest import SupabaseClient, SupabaseError
from budget_app.validation import ACCOUNT_TYPES, validate_account, validate_transaction


KINDS = {
    "expense": "Expenses",
    "income": "Income",
    "transfer": "Transfers",
}


class BudgetApp(App):
    def build(self):
        self.title = "Household Budget"
        self.root_box = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(10))
        try:
            self.api = SupabaseClient()
        except SupabaseError as error:
            self.api = None
            self.config_error = str(error)
        else:
            self.config_error = None
        self.show_config() if not self.api else self.show_auth()
        return self.root_box

    def _message(self, title, message):
        Popup(title=title, content=Label(text=message, halign="center"),
              size_hint=(0.85, 0.35)).open()

    def _reset(self, title, back=None):
        self.root_box.clear_widgets()
        header = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        if back:
            header.add_widget(Button(text="‹ Back", size_hint_x=None, width=dp(84),
                                     on_release=lambda *_: back()))
        header.add_widget(Label(text=title, bold=True, font_size="20sp"))
        self.root_box.add_widget(header)

    def _button(self, parent, text, callback, height=48):
        parent.add_widget(Button(text=text, size_hint_y=None, height=dp(height),
                                 on_release=lambda *_: callback()))

    def _confirm_delete(self, title, message, callback):
        content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(10))
        content.add_widget(Label(text=message, halign="center"))
        actions = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        popup = Popup(title=title, content=content, size_hint=(0.88, 0.34))
        cancel = Button(text="Cancel")
        delete = Button(text="Delete")
        cancel.bind(on_release=lambda *_: popup.dismiss())

        def confirm(*_):
            popup.dismiss()
            callback()

        delete.bind(on_release=confirm)
        actions.add_widget(cancel)
        actions.add_widget(delete)
        content.add_widget(actions)
        popup.open()

    def show_auth(self):
        self._reset("Household Budget")
        if not self.api:
            self.root_box.add_widget(Label(text=self.config_error + "\n\nConfigure the environment and restart."))
            return
        self.root_box.add_widget(Label(
            text="Your data is stored securely in your Supabase household.", size_hint_y=None,
            height=dp(52), halign="center"
        ))
        self.email = TextInput(hint_text="Email", multiline=False, size_hint_y=None, height=dp(48))
        self.password = TextInput(hint_text="Password (8+ characters)", password=True,
                                  multiline=False, size_hint_y=None, height=dp(48))
        self.root_box.add_widget(self.email)
        self.root_box.add_widget(self.password)
        self._button(self.root_box, "Sign in", self._sign_in)
        self._button(self.root_box, "Create account", self._sign_up)

    def show_config(self):
        self._reset("Supabase setup")
        self.root_box.add_widget(Label(
            text="Enter your Supabase project URL and publishable/anon key.\n"
                 "These values are public app configuration.",
            size_hint_y=None, height=dp(70), halign="center",
        ))
        url = TextInput(hint_text="Supabase URL (https://your-project.supabase.co)",
                        multiline=False, size_hint_y=None, height=dp(48))
        key = TextInput(hint_text="Supabase publishable/anon key", multiline=False,
                        size_hint_y=None, height=dp(48))
        self.root_box.add_widget(url)
        self.root_box.add_widget(key)
        save = Button(text="Continue", size_hint_y=None, height=dp(48))
        self.root_box.add_widget(save)

        def configure(*_):
            try:
                self.api = SupabaseClient(url.text, key.text)
                self.config_error = None
                self.show_auth()
            except SupabaseError as error:
                self._message("Configuration failed", str(error))

        save.bind(on_release=configure)

    def _sign_in(self):
        try:
            self.api.sign_in(self.email.text, self.password.text)
            self.show_home()
        except SupabaseError as error:
            self._message("Sign-in failed", str(error))

    def _sign_up(self):
        try:
            session_created = self.api.sign_up(self.email.text, self.password.text)
            if session_created:
                self.show_home()
            else:
                self._message("Check your email", "Confirm your email, then sign in.")
        except SupabaseError as error:
            self._message("Sign-up failed", str(error))

    def _load_accounts(self):
        return self.api.list_accounts()

    def show_home(self):
        try:
            accounts = self._load_accounts()
            transactions = self.api.list_transactions()
            balances = calculate_balances(accounts, transactions)
        except (SupabaseError, ValueError) as error:
            self._reset("Household Budget")
            self.root_box.add_widget(Label(
                text="Could not load your balances.\n{}".format(error),
                size_hint_y=None, height=dp(80), halign="center",
            ))
            self._button(self.root_box, "Retry", self.show_home)
            self._button(self.root_box, "Sign out", self._sign_out)
            return

        self._reset("Household Budget")
        total = sum(balances.values(), Decimal("0.00"))
        self.root_box.add_widget(Label(
            text="Combined balance\n{}".format(self._format_amount(total)),
            size_hint_y=None, height=dp(76), font_size="22sp", bold=True, halign="center",
        ))

        scroll = ScrollView()
        rows = BoxLayout(orientation="vertical", spacing=dp(5), size_hint_y=None)
        rows.bind(minimum_height=rows.setter("height"))
        rows.add_widget(Label(
            text="Accounts", size_hint_y=None, height=dp(34), bold=True, halign="left",
        ))
        if accounts:
            for account in accounts:
                line = BoxLayout(size_hint_y=None, height=dp(54), spacing=dp(8))
                line.add_widget(Label(
                    text="{} ({})".format(account["name"], account["account_type"]),
                    halign="left",
                ))
                line.add_widget(Label(
                    text=self._format_amount(balances[account["id"]]),
                    size_hint_x=None, width=dp(120), halign="right", bold=True,
                ))
                rows.add_widget(line)
        else:
            rows.add_widget(Label(
                text="Add an account to see its balance.",
                size_hint_y=None, height=dp(48), halign="left",
            ))

        rows.add_widget(Label(
            text="Recent activity", size_hint_y=None, height=dp(34), bold=True, halign="left",
        ))
        if transactions:
            for transaction in transactions[:5]:
                detail = "{} · {} · {}\n{}".format(
                    transaction["occurred_on"],
                    transaction["kind"].title(),
                    self._format_amount(Decimal(str(transaction["amount"]))),
                    transaction.get("description") or "No description",
                )
                rows.add_widget(Label(
                    text=detail, size_hint_y=None, height=dp(54), halign="left",
                ))
        else:
            rows.add_widget(Label(
                text="No transactions yet.",
                size_hint_y=None, height=dp(48), halign="left",
            ))
        scroll.add_widget(rows)
        self.root_box.add_widget(scroll)

        actions = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        for label, kind in (("Expenses", "expense"), ("Income", "income"), ("Transfer", "transfer")):
            actions.add_widget(Button(
                text=label, on_release=lambda _, item=kind: self.show_transactions(item),
            ))
        self.root_box.add_widget(actions)
        self._button(self.root_box, "Settings / Accounts", self.show_accounts, height=42)
        self._button(self.root_box, "Sign out", self._sign_out, height=42)

    @staticmethod
    def _format_amount(amount):
        return "{:,.2f}".format(amount)

    def _sign_out(self):
        self.api.sign_out()
        self.show_auth()

    def show_accounts(self):
        try:
            accounts = self._load_accounts()
        except SupabaseError as error:
            self._message("Accounts unavailable", str(error))
            return
        self._reset("Settings / Accounts", self.show_home)
        self._button(self.root_box, "＋ Add account", lambda: self.edit_account())
        self._button(self.root_box, "Categories & sub-categories", self.show_categories, height=42)
        scroll = ScrollView()
        rows = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        rows.bind(minimum_height=rows.setter("height"))
        for account in accounts:
            line = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(5))
            line.add_widget(Label(text="{} ({})".format(account["name"], account["account_type"])))
            line.add_widget(Button(text="Edit", size_hint_x=None, width=dp(65),
                                  on_release=lambda _, item=account: self.edit_account(item)))
            line.add_widget(Button(text="Delete", size_hint_x=None, width=dp(72),
                                  on_release=lambda _, item=account: self.delete_account(item)))
            rows.add_widget(line)
        if not accounts:
            rows.add_widget(Label(text="Add an account to start tracking transactions.",
                                  size_hint_y=None, height=dp(48)))
        scroll.add_widget(rows)
        self.root_box.add_widget(scroll)

    def show_categories(self):
        try: categories = self.api.list_categories()
        except SupabaseError as error: self._message("Categories unavailable", str(error)); return
        self._reset("Categories & sub-categories", self.show_accounts)
        self._button(self.root_box, "＋ Add category", lambda: self.edit_category())
        scroll = ScrollView(); rows = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None); rows.bind(minimum_height=rows.setter("height"))
        for category in categories:
            line = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(5))
            line.add_widget(Label(text="{} ({})".format(category["name"], category["kind"])))
            line.add_widget(Button(text="Edit", size_hint_x=None, width=dp(60), on_release=lambda _, item=category: self.edit_category(item)))
            line.add_widget(Button(text="Delete", size_hint_x=None, width=dp(70), on_release=lambda _, item=category: self._delete_category(item)))
            rows.add_widget(line)
            try: subs = self.api.list_subcategories(category["id"])
            except SupabaseError: subs = []
            for sub in subs:
                subline = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(5)); subline.add_widget(Label(text="  └ " + sub["name"]))
                subline.add_widget(Button(text="Edit", size_hint_x=None, width=dp(60), on_release=lambda _, item=sub, parent=category: self.edit_subcategory(parent, item)))
                subline.add_widget(Button(text="Delete", size_hint_x=None, width=dp(70), on_release=lambda _, item=sub: self._delete_subcategory(item)))
                rows.add_widget(subline)
            add = Button(text="＋ Add sub-category", size_hint_y=None, height=dp(38), on_release=lambda _, parent=category: self.edit_subcategory(parent))
            rows.add_widget(add)
        scroll.add_widget(rows); self.root_box.add_widget(scroll)

    def edit_category(self, category=None):
        form = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8)); name = TextInput(text=category["name"] if category else "", hint_text="Category name", multiline=False, size_hint_y=None, height=dp(46)); kind = Spinner(text=category["kind"] if category else "expense", values=("expense", "income"), size_hint_y=None, height=dp(46)); save = Button(text="Save", size_hint_y=None, height=dp(46)); form.add_widget(name); form.add_widget(kind); form.add_widget(save)
        popup = Popup(title="Edit category" if category else "New category", content=form, size_hint=(.88,.42))
        def persist(*_):
            try: self.api.save_category({"name": name.text.strip(), "kind": kind.text}, category.get("id") if category else None); popup.dismiss(); self.show_categories()
            except (ValueError, SupabaseError) as error: self._message("Could not save category", str(error))
        save.bind(on_release=persist); popup.open()

    def edit_subcategory(self, category, subcategory=None):
        form = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8)); name = TextInput(text=subcategory["name"] if subcategory else "", hint_text="Sub-category name", multiline=False, size_hint_y=None, height=dp(46)); save = Button(text="Save", size_hint_y=None, height=dp(46)); form.add_widget(name); form.add_widget(save); popup = Popup(title="Edit sub-category" if subcategory else "New sub-category", content=form, size_hint=(.88,.35))
        def persist(*_):
            try: self.api.save_subcategory({"name": name.text.strip(), "category_id": category["id"]}, subcategory.get("id") if subcategory else None); popup.dismiss(); self.show_categories()
            except (ValueError, SupabaseError) as error: self._message("Could not save sub-category", str(error))
        save.bind(on_release=persist); popup.open()

    def _delete_category(self, category):
        self._confirm_delete("Delete category", "Delete {} and its sub-categories?".format(category["name"]), lambda: self._delete_category_now(category))
    def _delete_category_now(self, category):
        try: self.api.delete_category(category["id"]); self.show_categories()
        except SupabaseError as error: self._message("Could not delete category", str(error))
    def _delete_subcategory(self, subcategory):
        self._confirm_delete("Delete sub-category", "Delete {}?".format(subcategory["name"]), lambda: self._delete_subcategory_now(subcategory))
    def _delete_subcategory_now(self, subcategory):
        try: self.api.delete_subcategory(subcategory["id"]); self.show_categories()
        except SupabaseError as error: self._message("Could not delete sub-category", str(error))

    def edit_account(self, account=None):
        form = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        name = TextInput(text=account["name"] if account else "", hint_text="Account name",
                         multiline=False, size_hint_y=None, height=dp(46))
        kind = Spinner(text=account["account_type"] if account else "checking",
                       values=ACCOUNT_TYPES, size_hint_y=None, height=dp(46))
        opening_balance = TextInput(
            text=str(account.get("opening_balance", "0.00")) if account else "0.00",
            hint_text="Opening balance before tracked transactions",
            multiline=False, size_hint_y=None, height=dp(46),
        )
        form.add_widget(name)
        form.add_widget(kind)
        form.add_widget(opening_balance)
        save = Button(text="Save", size_hint_y=None, height=dp(46))
        form.add_widget(save)
        popup = Popup(title="Edit account" if account else "New account", content=form,
                      size_hint=(0.88, 0.52))

        def persist(*_):
            try:
                self.api.save_account(validate_account(name.text, kind.text, opening_balance.text),
                                    account.get("id") if account else None)
                popup.dismiss()
                self.show_accounts()
            except (ValueError, SupabaseError) as error:
                self._message("Could not save account", str(error))
        save.bind(on_release=persist)
        popup.open()

    def delete_account(self, account):
        self._confirm_delete(
            "Delete account",
            "Delete {}? Accounts used by transactions cannot be deleted.".format(account["name"]),
            lambda: self._delete_account(account),
        )

    def _delete_account(self, account):
        try:
            self.api.delete_account(account["id"])
            self.show_accounts()
        except (SupabaseError, ValueError) as error:
            self._message("Could not delete account", str(error))

    def show_transactions(self, kind):
        try:
            accounts = self._load_accounts()
            categories = self.api.list_categories(kind) if kind in ("expense", "income") else []
            transactions = self.api.list_transactions(kind)
        except SupabaseError as error:
            self._message("Transactions unavailable", str(error))
            return
        self._reset(KINDS[kind], self.show_home)
        if not accounts:
            self.root_box.add_widget(Label(text="Create an account in Settings before adding transactions."))
            return
        self._button(self.root_box, "＋ Add " + kind, lambda: self.edit_transaction(kind, accounts, None, categories))
        account_names = {item["id"]: item["name"] for item in accounts}
        scroll = ScrollView()
        rows = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        rows.bind(minimum_height=rows.setter("height"))
        for item in transactions:
            source = account_names.get(item.get("from_account_id"), "")
            destination = account_names.get(item.get("to_account_id"), "")
            account_text = "{} → {}".format(source, destination) if kind == "transfer" else (
                source if kind == "expense" else destination)
            detail = "{} · {} · {} · {}".format(
                item["occurred_on"], item["amount"], account_text, item.get("description") or kind.title()
            )
            line = BoxLayout(size_hint_y=None, height=dp(58), spacing=dp(5))
            line.add_widget(Label(text=detail, halign="left", text_size=(dp(240), None)))
            line.add_widget(Button(text="Edit", size_hint_x=None, width=dp(56),
                                  on_release=lambda _, value=item: self.edit_transaction(kind, accounts, value, categories)))
            line.add_widget(Button(text="Delete", size_hint_x=None, width=dp(64),
                                  on_release=lambda _, value=item: self.delete_transaction(kind, value)))
            rows.add_widget(line)
        if not transactions:
            rows.add_widget(Label(text="No {} yet.".format(KINDS[kind].lower()),
                                  size_hint_y=None, height=dp(48)))
        scroll.add_widget(rows)
        self.root_box.add_widget(scroll)

    def edit_transaction(self, kind, accounts, transaction=None, categories=None):
        form = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(7))
        amount = TextInput(text=str(transaction["amount"]) if transaction else "",
                           hint_text="Amount (€)", input_filter="float", multiline=False,
                           size_hint_y=None, height=dp(42))
        description = TextInput(text=transaction.get("description", "") if transaction else "",
                                hint_text="Description (optional)", multiline=False,
                                size_hint_y=None, height=dp(42))
        occurred_on = TextInput(text=transaction["occurred_on"] if transaction else date.today().isoformat(),
                                hint_text="Date (YYYY-MM-DD)", multiline=False,
                                size_hint_y=None, height=dp(42))
        form.add_widget(Label(text="Date", size_hint_y=None, height=dp(22)))
        form.add_widget(occurred_on)
        categories = categories or ([] if kind == "transfer" else self.api.list_categories(kind))
        category_names = {item["name"]: item["id"] for item in categories}
        category = Spinner(text=next((x["name"] for x in categories if transaction and x["id"] == transaction.get("category_id")), "— Select —"), values=["— Select —"] + list(category_names), size_hint_y=None, height=dp(42))
        subcategories = self.api.list_subcategories(transaction.get("category_id")) if transaction and transaction.get("category_id") else []
        subcategory = Spinner(text=next((x["name"] for x in subcategories if transaction and x["id"] == transaction.get("subcategory_id")), "— Select —"), values=["— Select —"] + [x["name"] for x in subcategories], size_hint_y=None, height=dp(42))
        selected_subcategories = {"items": subcategories}
        def update_subcategories(_, selected):
            selected_id = category_names.get(selected)
            available = self.api.list_subcategories(selected_id) if selected_id else []
            selected_subcategories["items"] = available
            subcategory.values = ["— Select —"] + [x["name"] for x in available]
            subcategory.text = "— Select —"
        category.bind(text=update_subcategories)
        if kind != "transfer":
            form.add_widget(Label(text="Category", size_hint_y=None, height=dp(22)))
            form.add_widget(category)
            form.add_widget(Label(text="Sub-category", size_hint_y=None, height=dp(22)))
            form.add_widget(subcategory)
        from_choices = ["— Select —"] + [item["name"] for item in accounts]
        to_choices = list(from_choices)
        names_to_ids = {item["name"]: item["id"] for item in accounts}
        old_source = next((item["name"] for item in accounts
                           if transaction and item["id"] == transaction.get("from_account_id")), "— Select —")
        old_destination = next((item["name"] for item in accounts
                                if transaction and item["id"] == transaction.get("to_account_id")), "— Select —")
        source = Spinner(text=old_source if kind != "income" else "— Select —",
                         values=from_choices, size_hint_y=None, height=dp(42))
        destination = Spinner(text=old_destination if kind != "expense" else "— Select —",
                              values=to_choices, size_hint_y=None, height=dp(42))
        if kind == "expense":
            form.add_widget(Label(text="Account", size_hint_y=None, height=dp(22)))
            form.add_widget(source)
        elif kind == "income":
            form.add_widget(Label(text="Account", size_hint_y=None, height=dp(22)))
            form.add_widget(destination)
        if kind == "transfer":
            form.add_widget(source)
            form.add_widget(destination)
        if kind != "transfer":
            form.add_widget(Label(text="Amount (€)", size_hint_y=None, height=dp(22)))
            form.add_widget(amount)
            form.add_widget(Label(text="Description", size_hint_y=None, height=dp(22)))
            form.add_widget(description)
        save = Button(text="Save", size_hint_y=None, height=dp(44))
        form.add_widget(save)
        popup = Popup(title="Edit " + kind if transaction else "New " + kind,
                      content=form, size_hint=(0.9, 0.74))

        def persist(*_):
            try:
                if kind != "transfer" and not category_names.get(category.text):
                    raise ValueError("Choose a category.")
                data = validate_transaction(
                    kind, amount.text, description.text, occurred_on.text,
                    names_to_ids.get(source.text) if kind != "income" else None,
                    names_to_ids.get(destination.text) if kind != "expense" else None,
                    category_names.get(category.text) if kind != "transfer" else None,
                    next((x["id"] for x in selected_subcategories["items"] if x["name"] == subcategory.text), None) if kind != "transfer" else None,
                )
                self.api.save_transaction(data, transaction.get("id") if transaction else None)
                popup.dismiss()
                self.show_transactions(kind)
            except (ValueError, SupabaseError) as error:
                self._message("Could not save transaction", str(error))
        save.bind(on_release=persist)
        popup.open()

    def delete_transaction(self, kind, transaction):
        self._confirm_delete(
            "Delete transaction",
            "Delete this {} of {}?".format(kind, transaction["amount"]),
            lambda: self._delete_transaction(kind, transaction),
        )

    def _delete_transaction(self, kind, transaction):
        try:
            self.api.delete_transaction(transaction["id"])
            self.show_transactions(kind)
        except (ValueError, SupabaseError) as error:
            self._message("Could not delete transaction", str(error))


if __name__ == "__main__":
    BudgetApp().run()
