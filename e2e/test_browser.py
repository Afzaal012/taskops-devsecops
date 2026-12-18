import os
import uuid

import pytest
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

BASE = os.getenv("APP_URL", "http://test-app:8080")


@pytest.fixture
def browser():
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    driver = webdriver.Remote(
        command_executor=os.getenv("SELENIUM_URL", "http://127.0.0.1:4444"),
        options=options,
    )
    driver.implicitly_wait(5)
    yield driver
    driver.quit()


def login(driver, name, password):
    driver.get(BASE + "/auth/login")
    driver.find_element(By.NAME, "username").send_keys(name)
    driver.find_element(By.NAME, "password").send_keys(password)
    driver.find_element(By.CSS_SELECTOR, "input[type=submit]").click()


def test_register_login_create_edit_delete(browser):
    username = "demo_" + uuid.uuid4().hex[:10]
    password = uuid.uuid4().hex
    browser.get(BASE + "/auth/register")
    browser.find_element(By.NAME, "username").send_keys(username)
    browser.find_element(By.NAME, "password").send_keys(password)
    browser.find_element(By.CSS_SELECTOR, "input[type=submit]").click()
    WebDriverWait(browser, 10).until(lambda d: "/auth/login" in d.current_url)
    login(browser, username, password)
    browser.get(BASE + "/create")
    browser.find_element(By.NAME, "title").send_keys("CI test post")
    browser.find_element(By.NAME, "body").send_keys("Created by Selenium")
    browser.find_element(By.CSS_SELECTOR, "input[type=submit]").click()
    assert "CI test post" in browser.page_source
    browser.find_element(By.LINK_TEXT, "Edit").click()
    title = browser.find_element(By.NAME, "title")
    title.clear()
    title.send_keys("CI updated post")
    browser.find_element(By.CSS_SELECTOR, "input[type=submit]").click()
    assert "CI updated post" in browser.page_source
    browser.find_element(By.LINK_TEXT, "Edit").click()
    browser.find_element(By.CSS_SELECTOR, "input[value=Delete]").click()
    WebDriverWait(browser, 10).until(lambda d: d.switch_to.alert).accept()
    WebDriverWait(browser, 10).until(lambda d: "CI updated post" not in d.page_source)
    assert "CI updated post" not in browser.page_source


def test_invalid_login(browser):
    login(browser, "missing_" + uuid.uuid4().hex, "invalid-password")
    assert "Incorrect username" in browser.page_source
