import os
import uuid

import pytest
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

BASE = os.getenv("APP_URL", "http://test-app:8080")


@pytest.fixture
def browser():
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")

    driver = webdriver.Remote(
        command_executor=os.getenv(
            "SELENIUM_URL",
            "http://127.0.0.1:4444"
        ),
        options=options
    )

    driver.set_page_load_timeout(30)

    yield driver

    driver.quit()


def login(driver, name, password):
    driver.get(BASE + "/auth/login")

    wait = WebDriverWait(driver, 20)

    wait.until(
        EC.visibility_of_element_located(
            (By.NAME, "username")
        )
    ).send_keys(name)

    driver.find_element(
        By.NAME, "password"
    ).send_keys(password)

    driver.find_element(
        By.CSS_SELECTOR, "input[type=submit]"
    ).click()


def test_register_login_create_edit_delete(browser):

    wait = WebDriverWait(browser, 20)

    username = "demo_" + uuid.uuid4().hex[:10]
    password = uuid.uuid4().hex

    # Register user
    browser.get(BASE + "/auth/register")

    wait.until(
        EC.visibility_of_element_located(
            (By.NAME, "username")
        )
    ).send_keys(username)

    browser.find_element(
        By.NAME, "password"
    ).send_keys(password)

    browser.find_element(
        By.CSS_SELECTOR, "input[type=submit]"
    ).click()

    wait.until(EC.url_contains("/auth/login"))

    # Login user
    login(browser, username, password)

    wait.until(EC.url_to_be(BASE + "/"))

    # Create post
    browser.get(BASE + "/create")

    wait.until(
        EC.visibility_of_element_located(
            (By.NAME, "title")
        )
    ).send_keys("CI test post")

    browser.find_element(
        By.NAME, "body"
    ).send_keys("Created by Selenium")

    browser.find_element(
        By.CSS_SELECTOR, "input[type=submit]"
    ).click()

    wait.until(EC.url_to_be(BASE + "/"))

    wait.until(
        EC.text_to_be_present_in_element(
            (By.TAG_NAME, "body"),
            "CI test post"
        )
    )

    assert "CI test post" in browser.page_source

    # Edit post
    wait.until(
        EC.element_to_be_clickable(
            (By.LINK_TEXT, "Edit")
        )
    ).click()

    title = wait.until(
        EC.visibility_of_element_located(
            (By.NAME, "title")
        )
    )

    title.clear()
    title.send_keys("CI updated post")

    browser.find_element(
        By.CSS_SELECTOR, "input[type=submit]"
    ).click()

    wait.until(EC.url_to_be(BASE + "/"))

    wait.until(
        EC.text_to_be_present_in_element(
            (By.TAG_NAME, "body"),
            "CI updated post"
        )
    )

    assert "CI updated post" in browser.page_source

    # Delete post
    wait.until(
        EC.element_to_be_clickable(
            (By.LINK_TEXT, "Edit")
        )
    ).click()

    wait.until(
        EC.element_to_be_clickable(
            (By.CSS_SELECTOR, "input[value=Delete]")
        )
    ).click()

    wait.until(EC.alert_is_present()).accept()

    wait.until(EC.url_to_be(BASE + "/"))

    wait.until(
        lambda driver:
        "CI updated post" not in driver.page_source
    )

    assert "CI updated post" not in browser.page_source


def test_invalid_login(browser):

    login(
        browser,
        "missing_" + uuid.uuid4().hex,
        "invalid-password"
    )

    wait = WebDriverWait(browser, 20)

    wait.until(
        EC.text_to_be_present_in_element(
            (By.CLASS_NAME, "flash"),
            "Incorrect username"
        )
    )

    assert "Incorrect username" in browser.page_source
