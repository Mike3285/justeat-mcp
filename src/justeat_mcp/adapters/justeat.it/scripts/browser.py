import os
import json

from pathlib import Path
from datetime import datetime, timedelta, timezone
from camoufox.sync_api import Camoufox

cookies = json.loads(
    Path(os.environ["JE_COOKIE_FILE"]).read_text()
)

basket_id = input("Basket ID: ").strip()

restaurant_id = "201811"
restaurant_slug = "pizzaalgiulia"

saved_orders = {
    restaurant_id: {
        "basketId": basket_id,
        "basketExpirationDate": (
            datetime.now(timezone.utc) + timedelta(hours=24)
        ).isoformat(),
        "restaurantSeoName": restaurant_slug,
        "shippingType": "delivery",
        "status": "created",
        "isReserved": False
    }
}

with Camoufox(headless=False) as browser:

    context = browser.new_context()

    context.add_cookies([
        {
            "name": name,
            "value": value,
            "domain": ".justeat.it",
            "path": "/",
            "secure": True
        }
        for name, value in cookies.items()
    ])

    page = context.new_page()

    print("Opening Just Eat...")

    page.goto(
        "https://www.justeat.it",
        wait_until="domcontentloaded"
    )

    print("Restoring basket...")

    page.evaluate(
        """
        (orders) => {
            localStorage.setItem(
                "savedOrders",
                JSON.stringify(orders)
            );
        }
        """,
        saved_orders
    )

    print("Opening restaurant menu...")

    page.goto(
        f"https://www.justeat.it/restaurants-{restaurant_slug}/menu",
        wait_until="domcontentloaded"
    )

    print("Browser handoff initialized.")
    print("Current URL:", page.url)
    print("Verify basket contents in the browser.")

    input("Premi INVIO per chiudere il browser...")
