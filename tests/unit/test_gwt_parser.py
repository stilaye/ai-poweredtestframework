"""Port of SmartTestGen tests/unit/parsers/GWTParserSkill.test.ts."""

from testforge_genai.parsers import gwt


class TestParseFromText:
    def test_parses_single_feature_with_one_scenario(self):
        result = gwt.parse_from_text(
            """
            Feature: User Login
            Scenario: Successful login
            Given user is on the login page
            When user enters valid credentials
            Then user is redirected to the dashboard
            """
        )
        assert len(result) == 1
        assert result[0].feature == "User Login"
        assert len(result[0].scenarios) == 1

        scenario = result[0].scenarios[0]
        assert scenario.title == "Successful login"
        assert scenario.given == ["user is on the login page"]
        assert scenario.when == ["user enters valid credentials"]
        assert scenario.then == ["user is redirected to the dashboard"]

    def test_parses_multiple_scenarios_within_one_feature(self):
        result = gwt.parse_from_text(
            """
            Feature: Shopping Cart
            Scenario: Add item
            Given user views a product
            When user clicks Add to Cart
            Then item appears in cart
            Scenario: Remove item
            Given user has item in cart
            When user clicks Remove
            Then item is removed from cart
            """
        )
        assert len(result) == 1
        assert len(result[0].scenarios) == 2
        assert result[0].scenarios[0].title == "Add item"
        assert result[0].scenarios[1].title == "Remove item"

    def test_parses_multiple_features(self):
        result = gwt.parse_from_text(
            """
            Feature: Login
            Scenario: Valid login
            Given user is on login page
            When user submits form
            Then user is logged in

            Feature: Logout
            Scenario: User logs out
            Given user is authenticated
            When user clicks logout
            Then session is cleared
            """
        )
        assert len(result) == 2
        assert result[0].feature == "Login"
        assert result[1].feature == "Logout"

    def test_and_continuation_after_given(self):
        result = gwt.parse_from_text(
            """
            Feature: Password Reset
            Scenario: Reset email sent
            Given user is on login page
            And user clicks Forgot Password
            When user enters their email
            Then reset email is sent
            """
        )
        assert result[0].scenarios[0].given == [
            "user is on login page",
            "user clicks Forgot Password",
        ]

    def test_and_continuation_after_when(self):
        result = gwt.parse_from_text(
            """
            Feature: Checkout
            Scenario: Complete purchase
            Given user has items in cart
            When user enters payment details
            And user clicks Confirm Order
            Then order confirmation is shown
            """
        )
        assert result[0].scenarios[0].when == [
            "user enters payment details",
            "user clicks Confirm Order",
        ]

    def test_and_continuation_after_then(self):
        result = gwt.parse_from_text(
            """
            Feature: Notification
            Scenario: Email sent on order
            Given user places order
            When order is confirmed
            Then confirmation email is sent
            And order appears in history
            """
        )
        assert result[0].scenarios[0].then == [
            "confirmation email is sent",
            "order appears in history",
        ]

    def test_returns_empty_list_for_blank_input(self):
        assert gwt.parse_from_text("") == []
        assert gwt.parse_from_text("   \n\n   ") == []

    def test_ignores_lines_without_keywords(self):
        result = gwt.parse_from_text(
            """
            Feature: Search
            # This is a comment
            Scenario: Basic search
            Given user is on search page
            When user types a query
            Then results are displayed
            """
        )
        assert len(result[0].scenarios[0].given) == 1


class TestParseFromJson:
    def test_passes_through_structured_scenarios(self):
        payload = [
            {
                "feature": "API Auth",
                "scenarios": [
                    {
                        "title": "Token validation",
                        "given": ["valid token exists"],
                        "when": ["request is made"],
                        "then": ["response is 200"],
                    }
                ],
            }
        ]
        result = gwt.parse_from_json(payload)
        assert result[0].model_dump() == payload[0] | {
            "scenarios": [payload[0]["scenarios"][0]]
        }

    def test_returns_empty_for_empty_input(self):
        assert gwt.parse_from_json([]) == []
