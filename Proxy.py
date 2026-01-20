import sys
import subprocess
import socket
import requests
import urllib3
import winreg
import ctypes
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QLabel, QComboBox, 
                             QGroupBox, QTextEdit, QProgressBar, QFrame,
                             QLineEdit, QSpinBox, QCheckBox, QMessageBox,
                             QTabWidget, QTableWidget, QTableWidgetItem,
                             QHeaderView, QSplitter, QFileDialog, QDialog,
                             QDialogButtonBox)

from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer, QSettings
from PyQt6.QtGui import QFont, QPalette, QColor, QIcon, QAction, QDesktopServices
import json
import os
from datetime import datetime

# Отключаем предупреждения о небезопасных SSL соединениях
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class SystemProxyManager:
    """Класс для управления системным прокси Windows"""
    
    def __init__(self):
        self.INTERNET_SETTINGS = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r'Software\Microsoft\Windows\CurrentVersion\Internet Settings',
            0, winreg.KEY_ALL_ACCESS
        )
    
    def set_proxy(self, proxy_host, proxy_port, proxy_type="http", bypass_list="localhost;127.*;10.*;172.16.*;172.17.*;172.18.*;172.19.*;172.20.*;172.21.*;172.22.*;172.23.*;172.24.*;172.25.*;172.26.*;172.27.*;172.28.*;172.29.*;172.30.*;172.31.*;192.168.*"):
        """Установка системного прокси для всех приложений"""
        try:
            proxy_string = f"{proxy_host}:{proxy_port}"
            
            # Устанавливаем значения в реестре
            winreg.SetValueEx(self.INTERNET_SETTINGS, 'ProxyServer', 0, winreg.REG_SZ, proxy_string)
            winreg.SetValueEx(self.INTERNET_SETTINGS, 'ProxyEnable', 0, winreg.REG_DWORD, 1)
            
            # Для HTTPS прокси
            if proxy_type.lower() == "https":
                winreg.SetValueEx(self.INTERNET_SETTINGS, 'ProxyOverride', 0, winreg.REG_SZ, bypass_list)
            
            # Уведомляем систему об изменении настроек
            self.notify_system()
            
            return True, f"Системный прокси установлен: {proxy_string}"
            
        except Exception as e:
            return False, f"Ошибка установки прокси: {str(e)}"
    
    def disable_proxy(self):
        """Отключение системного прокси"""
        try:
            winreg.SetValueEx(self.INTERNET_SETTINGS, 'ProxyEnable', 0, winreg.REG_DWORD, 0)
            self.notify_system()
            return True, "Системный прокси отключен"
        except Exception as e:
            return False, f"Ошибка отключения прокси: {str(e)}"
    
    def get_current_proxy(self):
        """Получение текущих настроек прокси"""
        try:
            proxy_enabled = winreg.QueryValueEx(self.INTERNET_SETTINGS, 'ProxyEnable')[0]
            if proxy_enabled:
                proxy_server = winreg.QueryValueEx(self.INTERNET_SETTINGS, 'ProxyServer')[0]
                return True, proxy_server
            return False, None
        except:
            return False, None
    
    def notify_system(self):
        """Уведомление Windows об изменении настроек прокси"""
        INTERNET_OPTION_REFRESH = 37
        INTERNET_OPTION_SETTINGS_CHANGED = 39
        
        # Загружаем библиотеку wininet
        internet_set_option = ctypes.windll.Wininet.InternetSetOptionW
        
        # Отправляем уведомление об изменении настроек
        internet_set_option(0, INTERNET_OPTION_SETTINGS_CHANGED, 0, 0)
        internet_set_option(0, INTERNET_OPTION_REFRESH, 0, 0)
    
    def __del__(self):
        """Закрытие ключа реестра при удалении объекта"""
        if hasattr(self, 'INTERNET_SETTINGS'):
            winreg.CloseKey(self.INTERNET_SETTINGS)


class ProxyCheckerThread(QThread):
    """Поток для проверки прокси-сервера"""
    proxy_result = pyqtSignal(dict)
    progress_update = pyqtSignal(int)
    
    def __init__(self, proxy_host, proxy_port, proxy_type="http", timeout=10):
        super().__init__()
        self.proxy_host = proxy_host
        self.proxy_port = proxy_port
        self.proxy_type = proxy_type.lower()
        self.timeout = timeout
        self.is_running = True
    
    def run(self):
        try:
            self.progress_update.emit(10)
            
            # Формируем строку прокси
            proxy_url = f"{self.proxy_type}://{self.proxy_host}:{self.proxy_port}"
            
            # 1. Проверка через socket (быстрый пинг)
            self.progress_update.emit(20)
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)
            result = sock.connect_ex((self.proxy_host, int(self.proxy_port)))
            sock.close()
            
            is_alive = result == 0
            self.progress_update.emit(40)
            
            # 2. Проверка через реальный HTTP запрос
            latency = None
            country = None
            anonymity = "Unknown"
            
            if is_alive:
                import time
                start_time = time.time()
                try:
                    proxies = {
                        "http": proxy_url,
                        "https": proxy_url
                    }
                    
                    test_urls = [
                        "http://httpbin.org/ip",
                        "https://api.ipify.org?format=json",
                        "http://ip-api.com/json/"
                    ]
                    
                    for test_url in test_urls:
                        try:
                            response = requests.get(
                                test_url,
                                proxies=proxies,
                                timeout=self.timeout,
                                verify=False
                            )
                            
                            if response.status_code == 200:
                                latency = round((time.time() - start_time) * 1000, 2)
                                
                                # Пытаемся определить страну
                                if "ip-api.com" in test_url:
                                    try:
                                        data = response.json()
                                        country = data.get('country', 'Unknown')
                                        anonymity = "Transparent"
                                    except:
                                        pass
                                
                                # Проверяем анонимность
                                try:
                                    if test_url == "http://httpbin.org/ip":
                                        data = response.json()
                                        proxy_ip = data.get('origin', '')
                                        anonymity = "Elite" if proxy_ip else "Transparent"
                                except:
                                    pass
                                
                                break
                        except:
                            continue
                    
                except Exception as e:
                    print(f"Ошибка проверки прокси: {e}")
            
            self.progress_update.emit(80)
            
            # 3. Проверка поддержки HTTPS
            supports_https = False
            if is_alive and latency:
                try:
                    response = requests.get(
                        "https://httpbin.org/ip",
                        proxies=proxies,
                        timeout=self.timeout,
                        verify=False
                    )
                    supports_https = response.status_code == 200
                except:
                    supports_https = False
            
            self.progress_update.emit(90)
            
            result_data = {
                "host": self.proxy_host,
                "port": self.proxy_port,
                "type": self.proxy_type,
                "alive": is_alive,
                "latency": latency,
                "country": country,
                "anonymity": anonymity,
                "supports_https": supports_https,
                "status": "✅ Активен" if is_alive else "❌ Недоступен"
            }
            
            self.progress_update.emit(100)
            self.proxy_result.emit(result_data)
            
        except Exception as e:
            self.proxy_result.emit({
                "host": self.proxy_host,
                "port": self.proxy_port,
                "type": self.proxy_type,
                "alive": False,
                "latency": None,
                "country": None,
                "anonymity": "Unknown",
                "supports_https": False,
                "status": f"⚠️ Ошибка: {str(e)[:50]}..."
            })


class NetworkTools:
    """Класс с сетевыми утилитами"""
    
    @staticmethod
    def flush_dns():
        """Очистка DNS кэша Windows"""
        try:
            result = subprocess.run(
                ["ipconfig", "/flushdns"],
                capture_output=True,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            return result.returncode == 0, result.stdout
        except Exception as e:
            return False, str(e)
    
    @staticmethod
    def release_renew_ip():
        """Обновление IP адреса"""
        try:
            # Освобождаем IP
            subprocess.run(
                ["ipconfig", "/release"],
                capture_output=True,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            
            # Обновляем IP
            result = subprocess.run(
                ["ipconfig", "/renew"],
                capture_output=True,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            
            return result.returncode == 0, "IP адрес обновлен"
        except Exception as e:
            return False, str(e)
    
    @staticmethod
    def get_system_ip():
        """Получение текущего системного IP"""
        try:
            # Используем внешний сервис для определения IP
            response = requests.get("https://api.ipify.org?format=json", timeout=5)
            if response.status_code == 200:
                return response.json().get('ip'), None
            return None, "Не удалось получить IP"
        except Exception as e:
            return None, str(e)


class ProxyManagerApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.proxy_checker = None
        self.system_proxy = SystemProxyManager()
        self.network_tools = NetworkTools()
        self.current_proxy = None
        self.settings = QSettings("ProxyManager", "ProxyApp")
        self.is_dark_theme = True
        
        # Инициализируем все UI элементы как None
        self.connect_btn = None
        self.ping_btn = None
        self.log_text = None
        self.proxy_table = None
        self.theme_combo = None
        self.font_size = None
        self.timeout_spin = None
        self.auto_check = None
        self.save_passwords = None
        self.auto_disable = None
        
        self.init_ui()
        self.load_settings()
        self.load_proxy_list()
        self.check_current_system_proxy()
    
    def init_ui(self):
        """Инициализация пользовательского интерфейса"""
        self.setWindowTitle("System Proxy Manager v3.0 - Системный прокси")
        self.setGeometry(100, 100, 1000, 700)
        
        # Создаем центральный виджет и основной лайаут
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(15, 15, 15, 15)
        main_layout.setSpacing(10)
        
        # Создаем вкладки
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        
        # Вкладка подключения
        connect_tab = QWidget()
        self.setup_connect_tab(connect_tab)
        
        # Вкладка списка прокси
        list_tab = QWidget()
        self.setup_list_tab(list_tab)
        
        # Вкладка сетевых инструментов
        tools_tab = QWidget()
        self.setup_tools_tab(tools_tab)
        
        # Вкладка настроек
        settings_tab = QWidget()
        self.setup_settings_tab(settings_tab)
        
        self.tabs.addTab(connect_tab, "🌐 Системный прокси")
        self.tabs.addTab(list_tab, "📋 Список прокси")
        self.tabs.addTab(tools_tab, "🔧 Сетевые инструменты")
        self.tabs.addTab(settings_tab, "⚙️ Настройки")
        
        main_layout.addWidget(self.tabs)
        
        # Статус бар
        self.status_bar = self.statusBar()
        self.status_bar.showMessage("Готов к работе")
        
        # Создаем меню
        self.create_menu()
        
        # Теперь применяем тему, когда все элементы созданы
        self.apply_theme(self.is_dark_theme)
    
    def setup_connect_tab(self, tab):
        """Настройка вкладки подключения"""
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)
        
        # Информация о системном прокси
        info_group = QGroupBox("Текущий системный прокси")
        
        info_layout = QVBoxLayout()
        self.system_proxy_info = QLabel("Загрузка информации...")
        self.system_proxy_info.setStyleSheet("font-size: 12px; padding: 5px;")
        info_layout.addWidget(self.system_proxy_info)
        
        refresh_btn = QPushButton("🔄 Обновить информацию")
        refresh_btn.clicked.connect(self.check_current_system_proxy)
        info_layout.addWidget(refresh_btn)
        
        info_group.setLayout(info_layout)
        layout.addWidget(info_group)
        
        # Группа подключения
        connection_group = QGroupBox("Настройки системного прокси")
        
        connection_layout = QVBoxLayout()
        
        # Выбор типа прокси
        proxy_type_layout = QHBoxLayout()
        proxy_type_layout.addWidget(QLabel("Тип прокси:"))
        self.proxy_type_combo = QComboBox()
        self.proxy_type_combo.addItems(["HTTP", "HTTPS", "SOCKS4", "SOCKS5"])
        proxy_type_layout.addWidget(self.proxy_type_combo)
        proxy_type_layout.addStretch()
        connection_layout.addLayout(proxy_type_layout)
        
        # Поля для ввода хоста и порта
        host_port_layout = QHBoxLayout()
        host_port_layout.addWidget(QLabel("Хост:"))
        self.host_input = QLineEdit()
        self.host_input.setPlaceholderText("Введите IP или домен")
        self.host_input.setText("")
        
        host_port_layout.addWidget(self.host_input)
        host_port_layout.addWidget(QLabel("Порт:"))
        self.port_input = QSpinBox()
        self.port_input.setRange(1, 65535)
        self.port_input.setValue(8080)
        
        host_port_layout.addWidget(self.port_input)
        host_port_layout.addStretch()
        connection_layout.addLayout(host_port_layout)
        
        # Поля для аутентификации
        auth_layout = QHBoxLayout()
        auth_layout.addWidget(QLabel("Логин:"))
        self.login_input = QLineEdit()
        self.login_input.setPlaceholderText("Необязательно (для системного прокси)")
        auth_layout.addWidget(self.login_input)
        auth_layout.addWidget(QLabel("Пароль:"))
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Необязательно")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        auth_layout.addWidget(self.password_input)
        
        self.show_password = QCheckBox("Показать")
        self.show_password.stateChanged.connect(self.toggle_password_visibility)
        auth_layout.addWidget(self.show_password)
        auth_layout.addStretch()
        connection_layout.addLayout(auth_layout)
        
        # Исключения для прокси
        bypass_layout = QHBoxLayout()
        bypass_layout.addWidget(QLabel("Исключения:"))
        self.bypass_input = QLineEdit()
        self.bypass_input.setText("")
        self.bypass_input.setPlaceholderText("Адреса, которые будут обходить прокси")
        bypass_layout.addWidget(self.bypass_input)
        connection_layout.addLayout(bypass_layout)
        
        connection_group.setLayout(connection_layout)
        layout.addWidget(connection_group)
        
        # Кнопки управления
        button_layout = QHBoxLayout()
        
        # Кнопка подключения
        self.connect_btn = QPushButton("🌐 Установить системный прокси")
        self.connect_btn.clicked.connect(self.toggle_system_proxy)
        button_layout.addWidget(self.connect_btn)
        
        # Кнопка пинга
        self.ping_btn = QPushButton("🔍 Проверить прокси")
        self.ping_btn.clicked.connect(self.check_proxy)
        button_layout.addWidget(self.ping_btn)
        
        # Кнопка получения IP
        self.get_ip_btn = QPushButton("📡 Текущий IP системы")
        self.get_ip_btn.clicked.connect(self.get_system_ip)
        button_layout.addWidget(self.get_ip_btn)
        
        button_layout.addStretch()
        layout.addLayout(button_layout)
        
        # Прогресс бар
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)
        
        # Панель статуса
        status_frame = QFrame()
        status_frame.setFrameShape(QFrame.Shape.StyledPanel)
        
        status_layout = QVBoxLayout(status_frame)
        self.status_label = QLabel("Статус: Системный прокси не установлен")
        self.status_label.setStyleSheet("font-size: 14px; font-weight: bold;")
        status_layout.addWidget(self.status_label)
        
        self.details_label = QLabel("")
        self.details_label.setStyleSheet("color: #666; font-size: 12px;")
        status_layout.addWidget(self.details_label)
        
        self.ip_label = QLabel("Системный IP: Не определен")
        self.ip_label.setStyleSheet("color: #444; font-size: 12px;")
        status_layout.addWidget(self.ip_label)
        
        layout.addWidget(status_frame)
        
        # Журнал событий
        log_group = QGroupBox("Журнал системных изменений")
        
        log_layout = QVBoxLayout()
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMaximumHeight(120)
        log_layout.addWidget(self.log_text)
        
        # Кнопки управления журналом
        log_buttons = QHBoxLayout()
        clear_log_btn = QPushButton("Очистить журнал")
        clear_log_btn.clicked.connect(self.clear_log)
        log_buttons.addWidget(clear_log_btn)
        log_buttons.addStretch()
        log_layout.addLayout(log_buttons)
        
        log_group.setLayout(log_layout)
        layout.addWidget(log_group)
        
        # Предупреждение
        warning_label = QLabel("⚠️ Внимание: Системный прокси влияет на ВСЕ приложения в системе!")
        warning_label.setStyleSheet("color: #ff9800; font-weight: bold; padding: 5px;")
        layout.addWidget(warning_label)
        
        layout.addStretch()
    
    def setup_list_tab(self, tab):
        """Настройка вкладки списка прокси"""
        layout = QVBoxLayout(tab)
        
        # Панель управления списком
        list_controls = QHBoxLayout()
        
        self.add_proxy_btn = QPushButton("➕ Добавить прокси")
        self.add_proxy_btn.clicked.connect(self.show_add_proxy_dialog)
        list_controls.addWidget(self.add_proxy_btn)
        
        self.import_btn = QPushButton("📥 Импорт")
        self.import_btn.clicked.connect(self.import_proxies)
        list_controls.addWidget(self.import_btn)
        
        self.export_btn = QPushButton("📤 Экспорт")
        self.export_btn.clicked.connect(self.export_proxies)
        list_controls.addWidget(self.export_btn)
        
        self.remove_proxy_btn = QPushButton("🗑️ Удалить")
        self.remove_proxy_btn.clicked.connect(self.remove_proxy)
        list_controls.addWidget(self.remove_proxy_btn)
        
        self.test_all_btn = QPushButton("🔍 Проверить все")
        self.test_all_btn.clicked.connect(self.check_all_proxies)
        list_controls.addWidget(self.test_all_btn)
        
        list_controls.addStretch()
        layout.addLayout(list_controls)
        
        # Таблица прокси
        self.proxy_table = QTableWidget()
        self.proxy_table.setColumnCount(9)
        self.proxy_table.setHorizontalHeaderLabels([
            "Хост", "Порт", "Тип", "Статус", "Задержка", "Страна", 
            "Анонимность", "HTTPS", "Действия"
        ])
        
        # Настройка заголовков
        header = self.proxy_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(8, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(8, 200)
        
        layout.addWidget(self.proxy_table)
    
    def setup_tools_tab(self, tab):
        """Настройка вкладки сетевых инструментов"""
        layout = QVBoxLayout(tab)
        
        # Группа DNS инструментов
        dns_group = QGroupBox("DNS инструменты")
        dns_layout = QVBoxLayout()
        
        dns_info = QLabel("Очистка DNS кэша может решить проблемы с доступом к сайтам")
        dns_info.setStyleSheet("color: #666; font-size: 11px;")
        dns_layout.addWidget(dns_info)
        
        dns_buttons = QHBoxLayout()
        
        flush_dns_btn = QPushButton("🧹 Очистить DNS кэш")
        flush_dns_btn.clicked.connect(self.flush_dns_cache)
        dns_buttons.addWidget(flush_dns_btn)
        
        dns_buttons.addStretch()
        dns_layout.addLayout(dns_buttons)
        
        dns_group.setLayout(dns_layout)
        layout.addWidget(dns_group)
        
        # Группа IP инструментов
        ip_group = QGroupBox("IP инструменты")
        ip_layout = QVBoxLayout()
        
        ip_info = QLabel("Обновление IP адреса может потребоваться после смены сети")
        ip_info.setStyleSheet("color: #666; font-size: 11px;")
        ip_layout.addWidget(ip_info)
        
        ip_buttons = QHBoxLayout()
        
        release_renew_btn = QPushButton("🔄 Обновить IP адрес")
        release_renew_btn.clicked.connect(self.release_renew_ip)
        ip_buttons.addWidget(release_renew_btn)
        
        ip_buttons.addStretch()
        ip_layout.addLayout(ip_buttons)
        
        ip_group.setLayout(ip_layout)
        layout.addWidget(ip_group)
        
        # Группа тестирования сети
        test_group = QGroupBox("Тестирование сети")
        test_layout = QVBoxLayout()
        
        # Быстрые тесты
        quick_tests = QHBoxLayout()
        quick_tests.addWidget(QLabel("Быстрые тесты:"))
        
        test_urls = [
            ("Google", "https://www.google.com"),
            ("YouTube", "https://www.youtube.com"),
            ("GitHub", "https://github.com"),
            ("Яндекс", "https://ya.ru"),
        ]
        
        for name, url in test_urls:
            btn = QPushButton(name)
            btn.clicked.connect(lambda checked, u=url: self.test_network_access(u))
            quick_tests.addWidget(btn)
        
        quick_tests.addStretch()
        test_layout.addLayout(quick_tests)
        
        # Результаты тестов
        self.test_result = QTextEdit()
        self.test_result.setReadOnly(True)
        self.test_result.setMaximumHeight(150)
        test_layout.addWidget(self.test_result)
        
        test_group.setLayout(test_layout)
        layout.addWidget(test_group)
        
        layout.addStretch()
    
    def setup_settings_tab(self, tab):
        """Настройка вкладки настроек"""
        layout = QVBoxLayout(tab)
        
        # Настройки темы
        theme_group = QGroupBox("Внешний вид")
        theme_layout = QVBoxLayout()
        
        theme_switch_layout = QHBoxLayout()
        theme_switch_layout.addWidget(QLabel("Тема интерфейса:"))
        
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["🌙 Тёмная тема", "☀️ Светлая тема"])
        self.theme_combo.currentIndexChanged.connect(self.change_theme)
        theme_switch_layout.addWidget(self.theme_combo)
        
        theme_switch_layout.addStretch()
        theme_layout.addLayout(theme_switch_layout)
        
        # Настройки шрифта
        font_layout = QHBoxLayout()
        font_layout.addWidget(QLabel("Размер шрифта:"))
        
        self.font_size = QSpinBox()
        self.font_size.setRange(8, 20)
        self.font_size.setValue(10)
        self.font_size.valueChanged.connect(self.change_font_size)
        font_layout.addWidget(self.font_size)
        
        font_layout.addStretch()
        theme_layout.addLayout(font_layout)
        
        theme_group.setLayout(theme_layout)
        layout.addWidget(theme_group)
        
        # Настройки прокси
        conn_group = QGroupBox("Настройки прокси")
        conn_layout = QVBoxLayout()
        
        # Таймаут для проверки
        timeout_layout = QHBoxLayout()
        timeout_layout.addWidget(QLabel("Таймаут проверки (сек):"))
        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(1, 60)
        self.timeout_spin.setValue(10)
        timeout_layout.addWidget(self.timeout_spin)
        timeout_layout.addStretch()
        conn_layout.addLayout(timeout_layout)
        
        # Автоматическое отключение при выходе
        self.auto_disable = QCheckBox("Автоматически отключать прокси при закрытии программы")
        self.auto_disable.setChecked(True)
        conn_layout.addWidget(self.auto_disable)
        
        # Автопроверка
        self.auto_check = QCheckBox("Автоматически проверять прокси при добавлении")
        self.auto_check.setChecked(True)
        conn_layout.addWidget(self.auto_check)
        
        # Сохранять пароли
        self.save_passwords = QCheckBox("Сохранять пароли (небезопасно)")
        self.save_passwords.setChecked(False)
        conn_layout.addWidget(self.save_passwords)
        
        conn_group.setLayout(conn_layout)
        layout.addWidget(conn_group)
        
        # Кнопки управления
        settings_btn_layout = QHBoxLayout()
        
        save_btn = QPushButton("💾 Сохранить настройки")
        save_btn.clicked.connect(self.save_settings)
        settings_btn_layout.addWidget(save_btn)
        
        reset_btn = QPushButton("🔄 Сбросить настройки")
        reset_btn.clicked.connect(self.reset_settings)
        settings_btn_layout.addWidget(reset_btn)
        
        settings_btn_layout.addStretch()
        layout.addLayout(settings_btn_layout)
        
        # Информация о системе
        sys_info = QLabel(f"Версия: 3.0 | Системный прокси для Windows")
        sys_info.setStyleSheet("color: #666; font-size: 10px; margin-top: 20px;")
        layout.addWidget(sys_info)
        
        layout.addStretch()
    
    def create_menu(self):
        """Создание меню приложения"""
        menubar = self.menuBar()
        
        # Меню Файл
        file_menu = menubar.addMenu("Файл")
        
        import_action = QAction("Импорт прокси из файла...", self)
        import_action.triggered.connect(self.import_proxies)
        file_menu.addAction(import_action)
        
        export_action = QAction("Экспорт прокси в файл...", self)
        export_action.triggered.connect(self.export_proxies)
        file_menu.addAction(export_action)
        
        file_menu.addSeparator()
        
        clear_action = QAction("Очистить список прокси", self)
        clear_action.triggered.connect(self.clear_proxy_list)
        file_menu.addAction(clear_action)
        
        file_menu.addSeparator()
        
        exit_action = QAction("Выход", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)
        
        # Меню Прокси
        proxy_menu = menubar.addMenu("Прокси")
        
        enable_proxy_action = QAction("Включить системный прокси", self)
        enable_proxy_action.triggered.connect(self.enable_system_proxy)
        proxy_menu.addAction(enable_proxy_action)
        
        disable_proxy_action = QAction("Отключить системный прокси", self)
        disable_proxy_action.triggered.connect(self.disable_system_proxy)
        proxy_menu.addAction(disable_proxy_action)
        
        proxy_menu.addSeparator()
        
        quick_test_action = QAction("Быстрая проверка прокси", self)
        quick_test_action.triggered.connect(self.quick_test)
        proxy_menu.addAction(quick_test_action)
        
        # Меню Инструменты
        tools_menu = menubar.addMenu("Инструменты")
        
        flush_dns_action = QAction("Очистить DNS кэш", self)
        flush_dns_action.triggered.connect(self.flush_dns_cache)
        tools_menu.addAction(flush_dns_action)
        
        renew_ip_action = QAction("Обновить IP адрес", self)
        renew_ip_action.triggered.connect(self.release_renew_ip)
        tools_menu.addAction(renew_ip_action)
        
        # Меню Помощь
        help_menu = menubar.addMenu("Помощь")
        
        docs_action = QAction("Документация", self)
        docs_action.triggered.connect(self.show_documentation)
        help_menu.addAction(docs_action)
        
        about_action = QAction("О программе", self)
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)
    
    def apply_theme(self, dark=True):
        """Применение темы"""
        if dark:
            self.apply_dark_theme()
        else:
            self.apply_light_theme()
    
    def apply_dark_theme(self):
        """Применение темной темы"""
        dark_palette = QPalette()
        dark_palette.setColor(QPalette.ColorRole.Window, QColor(53, 53, 53))
        dark_palette.setColor(QPalette.ColorRole.WindowText, Qt.GlobalColor.white)
        dark_palette.setColor(QPalette.ColorRole.Base, QColor(35, 35, 35))
        dark_palette.setColor(QPalette.ColorRole.AlternateBase, QColor(53, 53, 53))
        dark_palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(25, 25, 25))
        dark_palette.setColor(QPalette.ColorRole.ToolTipText, Qt.GlobalColor.white)
        dark_palette.setColor(QPalette.ColorRole.Text, Qt.GlobalColor.white)
        dark_palette.setColor(QPalette.ColorRole.Button, QColor(53, 53, 53))
        dark_palette.setColor(QPalette.ColorRole.ButtonText, Qt.GlobalColor.white)
        dark_palette.setColor(QPalette.ColorRole.BrightText, Qt.GlobalColor.red)
        dark_palette.setColor(QPalette.ColorRole.Link, QColor(42, 130, 218))
        dark_palette.setColor(QPalette.ColorRole.Highlight, QColor(42, 130, 218))
        dark_palette.setColor(QPalette.ColorRole.HighlightedText, Qt.GlobalColor.black)
        
        self.setPalette(dark_palette)
        
        # Стили для темной темы
        base_style = """
            QMainWindow {
                background-color: #2b2b2b;
            }
            QGroupBox {
                font-weight: bold;
                border: 2px solid #555;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
                color: #ddd;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
            }
            QPushButton {
                background-color: #404040;
                color: white;
                border: 1px solid #555;
                padding: 8px 15px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #505050;
                border: 1px solid #666;
            }
            QPushButton:pressed {
                background-color: #303030;
            }
            QPushButton:disabled {
                background-color: #353535;
                color: #777;
            }
            QLineEdit, QSpinBox, QComboBox {
                background-color: #353535;
                color: white;
                border: 1px solid #555;
                padding: 5px;
                border-radius: 3px;
            }
            QLineEdit:hover, QSpinBox:hover, QComboBox:hover {
                border: 1px solid #666;
            }
            QTextEdit {
                background-color: #2b2b2b;
                color: #ddd;
                border: 1px solid #555;
                border-radius: 3px;
            }
            QTabWidget::pane {
                border: 1px solid #555;
                background-color: #2b2b2b;
            }
            QTabBar::tab {
                background-color: #353535;
                color: #ddd;
                padding: 8px 15px;
                margin-right: 2px;
                border: 1px solid #555;
            }
            QTabBar::tab:selected {
                background-color: #505050;
            }
            QTabBar::tab:hover {
                background-color: #404040;
            }
            QTableWidget {
                background-color: #2b2b2b;
                color: #ddd;
                gridline-color: #555;
                border: 1px solid #555;
                border-radius: 3px;
            }
            QHeaderView::section {
                background-color: #353535;
                color: white;
                padding: 5px;
                border: 1px solid #555;
            }
            QTableWidget::item {
                padding: 5px;
            }
            QTableWidget::item:selected {
                background-color: #505050;
            }
            QProgressBar {
                border: 1px solid #555;
                border-radius: 3px;
                text-align: center;
                background-color: #353535;
                color: white;
            }
            QProgressBar::chunk {
                background-color: #1565c0;
                border-radius: 2px;
            }
            QMenuBar {
                background-color: #353535;
                color: white;
                border: none;
            }
            QMenuBar::item:selected {
                background-color: #505050;
            }
            QMenu {
                background-color: #353535;
                color: white;
                border: 1px solid #555;
            }
            QMenu::item:selected {
                background-color: #505050;
            }
        """
        
        self.setStyleSheet(base_style)
        
        # Специальные стили для кнопок
        if self.connect_btn:
            self.connect_btn.setStyleSheet("""
                QPushButton {
                    background-color: #2e7d32;
                    color: white;
                    font-weight: bold;
                    border: none;
                    padding: 10px 20px;
                    border-radius: 5px;
                }
                QPushButton:hover {
                    background-color: #1b5e20;
                }
                QPushButton:disabled {
                    background-color: #555;
                    color: #999;
                }
            """)
        
        if self.ping_btn:
            self.ping_btn.setStyleSheet("""
                QPushButton {
                    background-color: #1565c0;
                    color: white;
                    font-weight: bold;
                    border: none;
                    padding: 10px 20px;
                    border-radius: 5px;
                }
                QPushButton:hover {
                    background-color: #0d47a1;
                }
                QPushButton:disabled {
                    background-color: #555;
                    color: #999;
                }
            """)
        
        if self.log_text:
            self.log_text.setStyleSheet("""
                QTextEdit {
                    background-color: #1e1e1e;
                    color: #00ff00;
                    border: 1px solid #555;
                    border-radius: 3px;
                    font-family: Consolas, monospace;
                    font-size: 11px;
                }
            """)
        
        self.is_dark_theme = True
    
    def apply_light_theme(self):
        """Применение светлой темы"""
        light_palette = QPalette()
        light_palette.setColor(QPalette.ColorRole.Window, QColor(240, 240, 240))
        light_palette.setColor(QPalette.ColorRole.WindowText, Qt.GlobalColor.black)
        light_palette.setColor(QPalette.ColorRole.Base, QColor(255, 255, 255))
        light_palette.setColor(QPalette.ColorRole.AlternateBase, QColor(245, 245, 245))
        light_palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(255, 255, 255))
        light_palette.setColor(QPalette.ColorRole.ToolTipText, Qt.GlobalColor.black)
        light_palette.setColor(QPalette.ColorRole.Text, Qt.GlobalColor.black)
        light_palette.setColor(QPalette.ColorRole.Button, QColor(240, 240, 240))
        light_palette.setColor(QPalette.ColorRole.ButtonText, Qt.GlobalColor.black)
        light_palette.setColor(QPalette.ColorRole.BrightText, Qt.GlobalColor.red)
        light_palette.setColor(QPalette.ColorRole.Link, QColor(0, 120, 215))
        light_palette.setColor(QPalette.ColorRole.Highlight, QColor(0, 120, 215))
        light_palette.setColor(QPalette.ColorRole.HighlightedText, Qt.GlobalColor.white)
        
        self.setPalette(light_palette)
        
        # Стили для светлой темы
        base_style = """
            QMainWindow {
                background-color: #f0f0f0;
            }
            QGroupBox {
                font-weight: bold;
                border: 2px solid #ccc;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
                color: #333;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
            }
            QPushButton {
                background-color: #e0e0e0;
                color: #333;
                border: 1px solid #ccc;
                padding: 8px 15px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #d0d0d0;
                border: 1px solid #bbb;
            }
            QPushButton:pressed {
                background-color: #c0c0c0;
            }
            QPushButton:disabled {
                background-color: #e8e8e8;
                color: #aaa;
            }
            QLineEdit, QSpinBox, QComboBox {
                background-color: white;
                color: #333;
                border: 1px solid #ccc;
                padding: 5px;
                border-radius: 3px;
            }
            QLineEdit:hover, QSpinBox:hover, QComboBox:hover {
                border: 1px solid #bbb;
            }
            QTextEdit {
                background-color: white;
                color: #333;
                border: 1px solid #ccc;
                border-radius: 3px;
            }
            QTabWidget::pane {
                border: 1px solid #ccc;
                background-color: white;
            }
            QTabBar::tab {
                background-color: #e8e8e8;
                color: #333;
                padding: 8px 15px;
                margin-right: 2px;
                border: 1px solid #ccc;
            }
            QTabBar::tab:selected {
                background-color: white;
                border-bottom: 2px solid #2196F3;
            }
            QTabBar::tab:hover {
                background-color: #f0f0f0;
            }
            QTableWidget {
                background-color: white;
                color: #333;
                gridline-color: #ddd;
                border: 1px solid #ccc;
                border-radius: 3px;
            }
            QHeaderView::section {
                background-color: #f0f0f0;
                color: #333;
                padding: 5px;
                border: 1px solid #ddd;
            }
            QTableWidget::item {
                padding: 5px;
            }
            QTableWidget::item:selected {
                background-color: #e3f2fd;
            }
            QProgressBar {
                border: 1px solid #ccc;
                border-radius: 3px;
                text-align: center;
                background-color: white;
                color: #333;
            }
            QProgressBar::chunk {
                background-color: #2196F3;
                border-radius: 2px;
            }
            QMenuBar {
                background-color: #f0f0f0;
                color: #333;
                border: none;
            }
            QMenuBar::item:selected {
                background-color: #e0e0e0;
            }
            QMenu {
                background-color: white;
                color: #333;
                border: 1px solid #ccc;
            }
            QMenu::item:selected {
                background-color: #e3f2fd;
            }
        """
        
        self.setStyleSheet(base_style)
        
        # Специальные стили для кнопок в светлой теме
        if self.connect_btn:
            self.connect_btn.setStyleSheet("""
                QPushButton {
                    background-color: #4CAF50;
                    color: white;
                    font-weight: bold;
                    border: none;
                    padding: 10px 20px;
                    border-radius: 5px;
                }
                QPushButton:hover {
                    background-color: #45a049;
                }
                QPushButton:disabled {
                    background-color: #a5d6a7;
                    color: #e8f5e9;
                }
            """)
        
        if self.ping_btn:
            self.ping_btn.setStyleSheet("""
                QPushButton {
                    background-color: #2196F3;
                    color: white;
                    font-weight: bold;
                    border: none;
                    padding: 10px 20px;
                    border-radius: 5px;
                }
                QPushButton:hover {
                    background-color: #1976D2;
                }
                QPushButton:disabled {
                    background-color: #90caf9;
                    color: #e3f2fd;
                }
            """)
        
        if self.log_text:
            self.log_text.setStyleSheet("""
                QTextEdit {
                    background-color: #f8f8f8;
                    color: #333;
                    border: 1px solid #ddd;
                    border-radius: 3px;
                    font-family: Consolas, monospace;
                    font-size: 11px;
                }
            """)
        
        self.is_dark_theme = False
    
    def check_current_system_proxy(self):
        """Проверка текущего системного прокси"""
        try:
            enabled, proxy_info = self.system_proxy.get_current_proxy()
            
            if enabled and proxy_info:
                info_text = f"✅ Прокси ВКЛЮЧЕН\nАдрес: {proxy_info}"
                self.status_label.setText(f"Статус: Системный прокси активен")
                self.connect_btn.setText("🔴 Отключить системный прокси")
                
                # Парсим информацию о прокси
                if ":" in proxy_info:
                    host, port = proxy_info.split(":", 1)
                    self.host_input.setText(host)
                    try:
                        self.port_input.setValue(int(port))
                    except:
                        pass
            else:
                info_text = "❌ Прокси ОТКЛЮЧЕН"
                self.status_label.setText("Статус: Прокси не установлен")
                self.connect_btn.setText("🌐 Установить прокси")
            
            self.system_proxy_info.setText(info_text)
            self.log_message("Информация о прокси обновлена")
            
        except Exception as e:
            self.system_proxy_info.setText(f"⚠️ Ошибка получения информации: {str(e)}")
            self.log_message(f"Ошибка при проверке прокси: {e}")
    
    def toggle_password_visibility(self, state):
        """Переключение видимости пароля"""
        if state == Qt.CheckState.Checked.value:
            self.password_input.setEchoMode(QLineEdit.EchoMode.Normal)
        else:
            self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
    
    def toggle_system_proxy(self):
        """Переключение системного прокси"""
        enabled, _ = self.system_proxy.get_current_proxy()
        
        if enabled:
            self.disable_system_proxy()
        else:
            self.enable_system_proxy()
    
    def enable_system_proxy(self):
        """Включение системного прокси"""
        host = self.host_input.text().strip()
        port = self.port_input.value()
        proxy_type = self.proxy_type_combo.currentText().lower()
        bypass_list = self.bypass_input.text().strip()
        
        if not host:
            QMessageBox.warning(self, "Ошибка", "Введите адрес прокси-сервера")
            return
        
        # Логирование
        self.log_message(f"Установка прокси: {host}:{port}")
        
        # Обновление статуса
        self.status_label.setText("Статус: Установка прокси...")
        if self.is_dark_theme:
            self.status_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #FF9800;")
        else:
            self.status_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #FF9800;")
        
        self.connect_btn.setEnabled(False)
        self.connect_btn.setText("⏳ Установка...")
        
        # Устанавливаем системный прокси
        success, message = self.system_proxy.set_proxy(host, port, proxy_type, bypass_list)
        
        if success:
            self.status_label.setText(f"Статус: Прокси установлен")
            if self.is_dark_theme:
                self.status_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #4CAF50;")
            else:
                self.status_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #4CAF50;")
            
            self.connect_btn.setText("🔴 Отключить прокси")
            self.connect_btn.setEnabled(True)
            
            self.details_label.setText(f"{proxy_type.upper()} прокси: {host}:{port}")
            self.log_message(f"✓ Прокси установлен: {host}:{port}")
            self.log_message("⚠️ ВНИМАНИЕ: Прокси теперь работает для ВСЕХ приложений в системе!")
            self.status_bar.showMessage(f"Установленный прокси: {host}:{port}")
            
            # Обновляем информацию
            self.check_current_system_proxy()
            
            # Получаем текущий IP системы
            self.get_system_ip()
            
            # Предупреждение для пользователя
            QMessageBox.information(self, "Прокси установлен",
                                 f"Прокси успешно установлен для всей системы!\n\n"
                                 f"Адрес: {host}:{port}\n"
                                 f"Тип: {proxy_type.upper()}\n\n"
                                 f"Теперь ВСЕ приложения будут использовать этот прокси.\n"
                                 f"Чтобы отключить, нажмите 'Отключить прокси'.")
        else:
            self.status_label.setText("Статус: Ошибка установки")
            if self.is_dark_theme:
                self.status_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #F44336;")
            else:
                self.status_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #F44336;")
            
            self.connect_btn.setText("🌐 Установить прокси")
            self.connect_btn.setEnabled(True)
            self.log_message(f"✗ Ошибка установки прокси: {message}")
            QMessageBox.warning(self, "Ошибка установки прокси", 
                             f"Не удалось установить прокси:\n{message}")
    
    def disable_system_proxy(self):
        """Отключение системного прокси"""
        reply = QMessageBox.question(self, "Отключение прокси",
                                   "Вы уверены, что хотите отключить прокси?\n\n"
                                   "Это повлияет на ВСЕ приложения в системе.",
                                   QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        
        if reply != QMessageBox.StandardButton.Yes:
            return
        
        self.log_message(f"Отключение прокси...")
        self.status_label.setText("Статус: Отключение прокси...")
        if self.is_dark_theme:
            self.status_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #FF9800;")
        else:
            self.status_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #FF9800;")
        
        success, message = self.system_proxy.disable_proxy()
        
        if success:
            self.status_label.setText("Статус: Прокси отключен")
            if self.is_dark_theme:
                self.status_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #F44336;")
            else:
                self.status_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #F44336;")
            
            self.connect_btn.setText("🌐 Установить прокси")
            self.details_label.setText("")
            
            self.log_message("✓ Прокси отключен")
            self.log_message("⚠️ ВНИМАНИЕ: Приложения теперь работают без прокси")
            self.status_bar.showMessage("Прокси отключен")
            
            # Обновляем информацию
            self.check_current_system_proxy()
            
            # Получаем текущий IP системы
            self.get_system_ip()
            
            QMessageBox.information(self, "Прокси отключен", 
                                 "Прокси успешно отключен.\n\n"
                                 "Все приложения теперь работают напрямую.")
        else:
            self.status_label.setText("Статус: Ошибка отключения")
            self.log_message(f"✗ Ошибка отключения прокси: {message}")
            QMessageBox.warning(self, "Ошибка отключения прокси", 
                             f"Не удалось отключить прокси:\n{message}")
    
    def check_proxy(self):
        """Проверка доступности прокси"""
        host = self.host_input.text().strip()
        port = self.port_input.value()
        proxy_type = self.proxy_type_combo.currentText().lower()
        
        if not host:
            QMessageBox.warning(self, "Ошибка", "Введите адрес прокси-сервера")
            return
        
        self.log_message(f"Проверка прокси {host}:{port}...")
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.ping_btn.setEnabled(False)
        
        # Используем таймаут из настроек
        timeout = self.timeout_spin.value() if self.timeout_spin else 10
        
        # Создаем и запускаем поток проверки
        self.proxy_checker = ProxyCheckerThread(
            host, port, proxy_type, timeout
        )
        self.proxy_checker.proxy_result.connect(self.on_check_result)
        self.proxy_checker.progress_update.connect(self.progress_bar.setValue)
        self.proxy_checker.start()
    
    def on_check_result(self, result):
        """Обработка результата проверки прокси"""
        self.progress_bar.setVisible(False)
        self.ping_btn.setEnabled(True)
        
        if result["alive"]:
            latency_info = f" ({result['latency']} мс)" if result['latency'] else ""
            country_info = f", Страна: {result['country']}" if result['country'] else ""
            anonymity_info = f", Анонимность: {result['anonymity']}" if result['anonymity'] != "Unknown" else ""
            
            self.log_message(f"✓ Прокси {result['host']}:{result['port']} доступен{latency_info}{country_info}{anonymity_info}")
            
            msg = f"✅ Прокси-сервер доступен!\n\n"
            msg += f"📊 Характеристики:\n"
            msg += f"• Тип: {result['type'].upper()}\n"
            msg += f"• Задержка: {result['latency'] or 'N/A'} мс\n"
            msg += f"• Страна: {result['country'] or 'Неизвестно'}\n"
            msg += f"• Анонимность: {result['anonymity']}\n"
            msg += f"• Поддержка HTTPS: {'Да' if result['supports_https'] else 'Нет'}\n\n"
            msg += f"Можно использовать для системного прокси!"
            
            QMessageBox.information(self, "Результат проверки", msg)
        else:
            self.log_message(f"✗ Прокси {result['host']}:{result['port']} недоступен")
            QMessageBox.warning(self, "Результат проверки", 
                             f"❌ Прокси-сервер недоступен!\n\n"
                             f"Статус: {result['status']}\n\n"
                             f"Не рекомендуется использовать прокси.")
    
    def get_system_ip(self):
        """Получение текущего системного IP"""
        self.log_message("Получение текущего IP...")
        ip, error = self.network_tools.get_system_ip()
        
        if ip:
            self.ip_label.setText(f"Системный IP: {ip}")
            self.log_message(f"✓ Текущий системный IP: {ip}")
            
            # Сохраняем IP в статусной строке
            self.status_bar.showMessage(f"Системный IP: {ip}")
        else:
            self.ip_label.setText("IP: Ошибка получения")
            self.log_message(f"✗ Ошибка получения IP: {error}")
    
    def test_network_access(self, url):
        """Тестирование доступа к сайту"""
        self.log_message(f"Тестирование доступа к {url}...")
        
        import time
        start_time = time.time()
        
        try:
            response = requests.get(url, timeout=10, allow_redirects=True)
            elapsed = round((time.time() - start_time) * 1000, 2)
            
            timestamp = datetime.now().strftime("%H:%M:%S")
            
            if response.status_code == 200:
                result = f"[{timestamp}] ✅ ДОСТУПЕН\n"
                result += f"URL: {url}\n"
                result += f"Время ответа: {elapsed} мс\n"
                result += f"Статус: {response.status_code}\n"
                result += "-" * 40 + "\n"
                
                self.test_result.append(result)
                self.log_message(f"✓ Доступ к {url} успешен ({elapsed} мс)")
            else:
                result = f"[{timestamp}] ⚠️ ОГРАНИЧЕН\n"
                result += f"URL: {url}\n"
                result += f"Время: {elapsed} мс\n"
                result += f"Статус: {response.status_code}\n"
                result += "-" * 40 + "\n"
                
                self.test_result.append(result)
                self.log_message(f"⚠️ Ограниченный доступ к {url}: статус {response.status_code}")
                
        except Exception as e:
            elapsed = round((time.time() - start_time) * 1000, 2)
            timestamp = datetime.now().strftime("%H:%M:%S")
            
            result = f"[{timestamp}] ❌ НЕДОСТУПЕН\n"
            result += f"URL: {url}\n"
            result += f"Время: {elapsed} мс\n"
            result += f"Ошибка: {str(e)[:100]}\n"
            result += "-" * 40 + "\n"
            
            self.test_result.append(result)
            self.log_message(f"✗ Нет доступа к {url}: {str(e)[:100]}")
    
    def flush_dns_cache(self):
        """Очистка DNS кэша"""
        reply = QMessageBox.question(self, "Очистка DNS",
                                   "Вы уверены, что хотите очистить DNS кэш?\n\n"
                                   "Это может решить проблемы с доступом к сайтам.",
                                   QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        
        if reply != QMessageBox.StandardButton.Yes:
            return
        
        self.log_message("Очистка DNS кэша...")
        success, message = self.network_tools.flush_dns()
        
        if success:
            self.log_message("✓ DNS кэш успешно очищен")
            QMessageBox.information(self, "DNS кэш очищен", 
                                 "DNS кэш успешно очищен.\n\n"
                                 "Проблемы с доступом к сайтам могут быть решены.")
        else:
            self.log_message(f"✗ Ошибка очистки DNS кэша: {message}")
            QMessageBox.warning(self, "Ошибка очистки DNS", 
                             f"Не удалось очистить DNS кэш:\n{message}")
    
    def release_renew_ip(self):
        """Обновление IP адреса"""
        reply = QMessageBox.question(self, "Обновление IP",
                                   "Вы уверены, что хотите обновить IP адрес?\n\n"
                                   "Сетевое соединение будет временно прервано.",
                                   QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        
        if reply != QMessageBox.StandardButton.Yes:
            return
        
        self.log_message("Обновление IP адреса...")
        success, message = self.network_tools.release_renew_ip()
        
        if success:
            self.log_message("✓ IP адрес успешно обновлен")
            QMessageBox.information(self, "IP обновлен", 
                                 "IP адрес успешно обновлен.\n\n"
                                 "Возможно, потребуется перезагрузка некоторых приложений.")
        else:
            self.log_message(f"✗ Ошибка обновления IP адреса: {message}")
            QMessageBox.warning(self, "Ошибка обновления IP", 
                             f"Не удалось обновить IP адрес:\n{message}")
    
    def clear_log(self):
        """Очистка журнала"""
        self.log_text.clear()
        self.log_message("Журнал очищен")
    
    def load_proxy_list(self):
        """Загрузка списка прокси"""
        # Тестовые данные
        test_proxies = [
            ("192.168.1.65", 1942, "http", "Проверен", None, None, None, False),
            ("10.0.0.1", 3128, "https", "Не проверен", None, None, None, False),
            ("proxy.example.com", 8888, "socks5", "Не проверен", None, None, None, False),
        ]
        
        self.update_proxy_table(test_proxies)
    
    def update_proxy_table(self, proxies):
        """Обновление таблицы прокси"""
        if not self.proxy_table:
            return
            
        self.proxy_table.setRowCount(len(proxies))
        
        for i, (host, port, ptype, status, latency, country, anonymity, https) in enumerate(proxies):
            self.proxy_table.setItem(i, 0, QTableWidgetItem(host))
            self.proxy_table.setItem(i, 1, QTableWidgetItem(str(port)))
            self.proxy_table.setItem(i, 2, QTableWidgetItem(ptype.upper()))
            
            # Статус
            status_item = QTableWidgetItem(status)
            if "Активен" in status or "✅" in status:
                if self.is_dark_theme:
                    status_item.setForeground(QColor("#4CAF50"))
                else:
                    status_item.setForeground(QColor("#2e7d32"))
            elif "Ошибка" in status or "❌" in status or "⚠️" in status:
                if self.is_dark_theme:
                    status_item.setForeground(QColor("#F44336"))
                else:
                    status_item.setForeground(QColor("#c62828"))
            else:
                if self.is_dark_theme:
                    status_item.setForeground(QColor("#FF9800"))
                else:
                    status_item.setForeground(QColor("#ef6c00"))
            
            self.proxy_table.setItem(i, 3, status_item)
            
            # Задержка
            latency_text = f"{latency} мс" if latency else "N/A"
            latency_item = QTableWidgetItem(latency_text)
            if latency:
                if latency < 100:
                    if self.is_dark_theme:
                        latency_item.setForeground(QColor("#4CAF50"))
                    else:
                        latency_item.setForeground(QColor("#2e7d32"))
                elif latency < 500:
                    if self.is_dark_theme:
                        latency_item.setForeground(QColor("#FF9800"))
                    else:
                        latency_item.setForeground(QColor("#ef6c00"))
                else:
                    if self.is_dark_theme:
                        latency_item.setForeground(QColor("#F44336"))
                    else:
                        latency_item.setForeground(QColor("#c62828"))
            
            self.proxy_table.setItem(i, 4, latency_item)
            
            # Страна
            self.proxy_table.setItem(i, 5, QTableWidgetItem(country or "N/A"))
            
            # Анонимность
            self.proxy_table.setItem(i, 6, QTableWidgetItem(anonymity or "N/A"))
            
            # HTTPS поддержка
            https_item = QTableWidgetItem("✅ Да" if https else "❌ Нет")
            self.proxy_table.setItem(i, 7, https_item)
            
            # Кнопки действий
            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(5, 2, 5, 2)
            
            use_btn = QPushButton("Использовать")
            use_btn.setFixedHeight(25)
            use_btn.clicked.connect(lambda checked, h=host, p=port, t=ptype: self.use_proxy_from_list(h, p, t))
            action_layout.addWidget(use_btn)
            
            test_btn = QPushButton("Проверить")
            test_btn.setFixedHeight(25)
            test_btn.clicked.connect(lambda checked, h=host, p=port, t=ptype: self.check_specific_proxy(h, p, t))
            action_layout.addWidget(test_btn)
            
            self.proxy_table.setCellWidget(i, 8, action_widget)
    
    def use_proxy_from_list(self, host, port, proxy_type):
        """Использование прокси из списка"""
        self.host_input.setText(host)
        self.port_input.setValue(int(port))
        
        # Устанавливаем тип прокси
        index = self.proxy_type_combo.findText(proxy_type.upper())
        if index >= 0:
            self.proxy_type_combo.setCurrentIndex(index)
        
        self.log_message(f"Выбран прокси: {host}:{port} ({proxy_type})")
        
        # Переключаемся на вкладку подключения
        self.tabs.setCurrentIndex(0)
    
    def check_specific_proxy(self, host, port, proxy_type):
        """Проверка конкретного прокси из списка"""
        self.use_proxy_from_list(host, port, proxy_type)
        self.check_proxy()
    
    def show_add_proxy_dialog(self):
        """Показать диалог добавления прокси"""
        dialog = QDialog(self)
        dialog.setWindowTitle("Добавить прокси")
        dialog.setModal(True)
        dialog.resize(400, 250)
        
        layout = QVBoxLayout(dialog)
        
        # Поля ввода
        form_layout = QVBoxLayout()
        
        # Хост
        host_layout = QHBoxLayout()
        host_layout.addWidget(QLabel("Хост:"))
        host_input = QLineEdit()
        host_input.setPlaceholderText("proxy.example.com")
        host_layout.addWidget(host_input)
        form_layout.addLayout(host_layout)
        
        # Порт
        port_layout = QHBoxLayout()
        port_layout.addWidget(QLabel("Порт:"))
        port_input = QSpinBox()
        port_input.setRange(1, 65535)
        port_input.setValue(8080)
        port_layout.addWidget(port_input)
        form_layout.addLayout(port_layout)
        
        # Тип
        type_layout = QHBoxLayout()
        type_layout.addWidget(QLabel("Тип:"))
        type_combo = QComboBox()
        type_combo.addItems(["HTTP", "HTTPS", "SOCKS4", "SOCKS5"])
        type_layout.addWidget(type_combo)
        form_layout.addLayout(type_layout)
        
        layout.addLayout(form_layout)
        
        # Кнопки
        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        button_box.accepted.connect(lambda: self.add_proxy_to_list(
            host_input.text(), port_input.value(), type_combo.currentText(), dialog
        ))
        button_box.rejected.connect(dialog.reject)
        layout.addWidget(button_box)
        
        dialog.exec()
    
    def add_proxy_to_list(self, host, port, proxy_type, dialog):
        """Добавление прокси в список"""
        if not host:
            QMessageBox.warning(dialog, "Ошибка", "Введите хост")
            return
        
        # Добавляем в таблицу
        row = self.proxy_table.rowCount()
        self.proxy_table.insertRow(row)
        
        self.proxy_table.setItem(row, 0, QTableWidgetItem(host))
        self.proxy_table.setItem(row, 1, QTableWidgetItem(str(port)))
        self.proxy_table.setItem(row, 2, QTableWidgetItem(proxy_type))
        self.proxy_table.setItem(row, 3, QTableWidgetItem("Не проверен"))
        self.proxy_table.setItem(row, 4, QTableWidgetItem("N/A"))
        self.proxy_table.setItem(row, 5, QTableWidgetItem("N/A"))
        self.proxy_table.setItem(row, 6, QTableWidgetItem("N/A"))
        self.proxy_table.setItem(row, 7, QTableWidgetItem("N/A"))
        
        # Кнопки действий
        action_widget = QWidget()
        action_layout = QHBoxLayout(action_widget)
        action_layout.setContentsMargins(5, 2, 5, 2)
        
        use_btn = QPushButton("Использовать")
        use_btn.setFixedHeight(25)
        use_btn.clicked.connect(lambda checked, h=host, p=port, t=proxy_type.lower(): 
                               self.use_proxy_from_list(h, p, t))
        action_layout.addWidget(use_btn)
        
        test_btn = QPushButton("Проверить")
        test_btn.setFixedHeight(25)
        test_btn.clicked.connect(lambda checked, h=host, p=port, t=proxy_type.lower(): 
                                self.check_specific_proxy(h, p, t))
        action_layout.addWidget(test_btn)
        
        self.proxy_table.setCellWidget(row, 8, action_widget)
        
        self.log_message(f"Добавлен прокси: {host}:{port} ({proxy_type})")
        
        # Автоматическая проверка если включена
        if self.auto_check and self.auto_check.isChecked():
            self.check_specific_proxy(host, port, proxy_type.lower())
        
        dialog.accept()
    
    def remove_proxy(self):
        """Удаление выбранного прокси"""
        current_row = self.proxy_table.currentRow()
        if current_row >= 0:
            host = self.proxy_table.item(current_row, 0).text()
            port = self.proxy_table.item(current_row, 1).text()
            self.proxy_table.removeRow(current_row)
            self.log_message(f"Удален прокси: {host}:{port}")
    
    def clear_proxy_list(self):
        """Очистка всего списка прокси"""
        reply = QMessageBox.question(self, "Очистка списка",
                                   "Вы уверены, что хотите очистить весь список прокси?",
                                   QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply == QMessageBox.StandardButton.Yes:
            self.proxy_table.setRowCount(0)
            self.log_message("Список прокси очищен")
    
    def check_all_proxies(self):
        """Проверка всех прокси в списке"""
        row_count = self.proxy_table.rowCount()
        if row_count == 0:
            QMessageBox.information(self, "Информация", "Список прокси пуст")
            return
        
        self.log_message(f"Начинаю проверку {row_count} прокси...")
        
        for row in range(row_count):
            host = self.proxy_table.item(row, 0).text()
            port = self.proxy_table.item(row, 1).text()
            proxy_type = self.proxy_table.item(row, 2).text().lower()
            
            # Здесь можно добавить массовую проверку
            # В текущей версии просто логируем
            self.log_message(f"Проверка {row+1}/{row_count}: {host}:{port}")
    
    def import_proxies(self):
        """Импорт прокси из файла"""
        file_name, _ = QFileDialog.getOpenFileName(
            self, "Импорт прокси", "", 
            "Text Files (*.txt);;JSON Files (*.json);;All Files (*.*)"
        )
        
        if file_name:
            try:
                with open(file_name, 'r', encoding='utf-8') as f:
                    content = f.read()
                    
                # Парсим прокси (простая реализация)
                proxies = []
                for line in content.split('\n'):
                    line = line.strip()
                    if line and not line.startswith('#'):
                        parts = line.split(':')
                        if len(parts) >= 2:
                            host = parts[0]
                            port = int(parts[1]) if parts[1].isdigit() else 8080
                            proxy_type = parts[2] if len(parts) > 2 else "http"
                            proxies.append((host, port, proxy_type, "Не проверен", None, None, None, False))
                
                if proxies:
                    current_rows = self.proxy_table.rowCount()
                    self.proxy_table.setRowCount(current_rows + len(proxies))
                    
                    for i, (host, port, ptype, status, latency, country, anonymity, https) in enumerate(proxies):
                        row = current_rows + i
                        self.proxy_table.setItem(row, 0, QTableWidgetItem(host))
                        self.proxy_table.setItem(row, 1, QTableWidgetItem(str(port)))
                        self.proxy_table.setItem(row, 2, QTableWidgetItem(ptype.upper()))
                        self.proxy_table.setItem(row, 3, QTableWidgetItem(status))
                        self.proxy_table.setItem(row, 4, QTableWidgetItem("N/A"))
                        self.proxy_table.setItem(row, 5, QTableWidgetItem("N/A"))
                        self.proxy_table.setItem(row, 6, QTableWidgetItem("N/A"))
                        self.proxy_table.setItem(row, 7, QTableWidgetItem("N/A"))
                    
                    self.log_message(f"Импортировано {len(proxies)} прокси из {file_name}")
                    QMessageBox.information(self, "Импорт", f"Успешно импортировано {len(proxies)} прокси")
                else:
                    QMessageBox.warning(self, "Импорт", "Не удалось найти прокси в файле")
                    
            except Exception as e:
                QMessageBox.critical(self, "Ошибка импорта", f"Ошибка при импорте: {str(e)}")
    
    def export_proxies(self):
        """Экспорт прокси в файл"""
        if self.proxy_table.rowCount() == 0:
            QMessageBox.warning(self, "Экспорт", "Список прокси пуст")
            return
        
        file_name, _ = QFileDialog.getSaveFileName(
            self, "Экспорт прокси", "proxies.txt",
            "Text Files (*.txt);;JSON Files (*.json);;All Files (*.*)"
        )
        
        if file_name:
            try:
                proxies = []
                for row in range(self.proxy_table.rowCount()):
                    host = self.proxy_table.item(row, 0).text()
                    port = self.proxy_table.item(row, 1).text()
                    proxy_type = self.proxy_table.item(row, 2).text().lower()
                    proxies.append(f"{host}:{port}:{proxy_type}")
                
                with open(file_name, 'w', encoding='utf-8') as f:
                    f.write('# Экспорт прокси из Proxy Manager\n')
                    f.write('# Формат: host:port:type\n')
                    f.write('\n'.join(proxies))
                
                self.log_message(f"Экспортировано {len(proxies)} прокси в {file_name}")
                QMessageBox.information(self, "Экспорт", f"Успешно экспортировано {len(proxies)} прокси")
                
            except Exception as e:
                QMessageBox.critical(self, "Ошибка экспорта", f"Ошибка при экспорте: {str(e)}")
    
    def change_theme(self):
        """Смена темы"""
        if not self.theme_combo:
            return
            
        theme_index = self.theme_combo.currentIndex()
        
        if theme_index == 0:  # Темная тема
            self.apply_dark_theme()
        elif theme_index == 1:  # Светлая тема
            self.apply_light_theme()
        
        # Обновляем таблицу при смене темы
        if self.proxy_table:
            self.update_proxy_table_from_current()
    
    def update_proxy_table_from_current(self):
        """Обновление таблицы с текущими данными"""
        if not self.proxy_table:
            return
            
        rows = self.proxy_table.rowCount()
        for row in range(rows):
            # Обновляем цвета в зависимости от темы
            status_item = self.proxy_table.item(row, 3)
            if status_item:
                status = status_item.text()
                if "Активен" in status or "✅" in status:
                    if self.is_dark_theme:
                        status_item.setForeground(QColor("#4CAF50"))
                    else:
                        status_item.setForeground(QColor("#2e7d32"))
                elif "Ошибка" in status or "❌" in status or "⚠️" in status:
                    if self.is_dark_theme:
                        status_item.setForeground(QColor("#F44336"))
                    else:
                        status_item.setForeground(QColor("#c62828"))
                else:
                    if self.is_dark_theme:
                        status_item.setForeground(QColor("#FF9800"))
                    else:
                        status_item.setForeground(QColor("#ef6c00"))
    
    def change_font_size(self, size):
        """Изменение размера шрифта"""
        if self.font_size:
            font = QFont()
            font.setPointSize(size)
            self.setFont(font)
    
    def save_settings(self):
        """Сохранение настроек"""
        try:
            # Сохраняем настройки темы
            if self.theme_combo:
                self.settings.setValue("theme", self.theme_combo.currentIndex())
            
            if self.font_size:
                self.settings.setValue("font_size", self.font_size.value())
            
            if self.timeout_spin:
                self.settings.setValue("timeout", self.timeout_spin.value())
            
            if self.auto_check:
                self.settings.setValue("auto_check", self.auto_check.isChecked())
            
            if self.save_passwords:
                self.settings.setValue("save_passwords", self.save_passwords.isChecked())
            
            if self.auto_disable:
                self.settings.setValue("auto_disable", self.auto_disable.isChecked())
            
            self.log_message("Настройки сохранены")
            QMessageBox.information(self, "Настройки", "Настройки успешно сохранены")
        except Exception as e:
            self.log_message(f"Ошибка сохранения настроек: {e}")
    
    def load_settings(self):
        """Загрузка настроек"""
        try:
            # Загружаем настройки темы
            theme_index = self.settings.value("theme", 0, type=int)
            if self.theme_combo:
                self.theme_combo.setCurrentIndex(theme_index)
            
            # Загружаем другие настройки
            font_size = self.settings.value("font_size", 10, type=int)
            if self.font_size:
                self.font_size.setValue(font_size)
                self.change_font_size(font_size)
            
            timeout = self.settings.value("timeout", 10, type=int)
            if self.timeout_spin:
                self.timeout_spin.setValue(timeout)
            
            auto_check = self.settings.value("auto_check", True, type=bool)
            if self.auto_check:
                self.auto_check.setChecked(auto_check)
            
            save_passwords = self.settings.value("save_passwords", False, type=bool)
            if self.save_passwords:
                self.save_passwords.setChecked(save_passwords)
            
            auto_disable = self.settings.value("auto_disable", True, type=bool)
            if self.auto_disable:
                self.auto_disable.setChecked(auto_disable)
                
        except Exception as e:
            self.log_message(f"Ошибка загрузки настроек: {e}")
    
    def reset_settings(self):
        """Сброс настроек"""
        reply = QMessageBox.question(self, "Сброс настроек",
                                   "Вы уверены, что хотите сбросить все настройки?",
                                   QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply == QMessageBox.StandardButton.Yes:
            self.settings.clear()
            
            # Сбрасываем UI к значениям по умолчанию
            if self.theme_combo:
                self.theme_combo.setCurrentIndex(0)
                self.apply_theme(True)  # Применяем темную тему по умолчанию
            
            if self.font_size:
                self.font_size.setValue(10)
                self.change_font_size(10)
            
            if self.timeout_spin:
                self.timeout_spin.setValue(10)
            
            if self.auto_check:
                self.auto_check.setChecked(True)
            
            if self.save_passwords:
                self.save_passwords.setChecked(False)
            
            if self.auto_disable:
                self.auto_disable.setChecked(True)
            
            self.log_message("Настройки сброшены к значениям по умолчанию")
            QMessageBox.information(self, "Сброс настроек", "Настройки сброшены")
    
    def quick_test(self):
        """Быстрая проверка прокси"""
        self.check_proxy()
    
    def show_documentation(self):
        """Показать документацию"""
        QMessageBox.information(self, "Документация",
                             "<h2>System Proxy Manager - Документация</h2>"
                             "<h3>Основные функции:</h3>"
                             "<ul>"
                             "<li><b>Прокси:</b> Устанавливает прокси для ВСЕХ приложений.</li>"
                             "<li><b>Проверка прокси:</b> Тестирует доступность перед установкой</li>"
                             "<li><b>Управление списком:</b> Сохраняйте и загружайте списки прокси</li>"
                             "<li><b>Сетевые инструменты:</b> Очистка DNS, обновление IP</li>"
                             "</ul>"
                             "<h3>Важно:</h3>"
                             "<ul>"
                             "<li>Прокси работает для всех браузеров и программ</li>"
                             "<li>Рекомендуется запуск от имени администратора</li>"
                             "<li>При отключении все программы возвращаются к прямому подключению</li>"
                             "</ul>")
    
    def show_about(self):
        """Показать информацию о программе"""
        QMessageBox.about(self, "О программе",
                       "<h2>AProxy</h2>"
                       "<p><b>Прокси-менеджер для Windows</b></p>"
                       "<p>Функции:</p>"
                       "<ul>"
                       "<li>Установка прокси для всех приложений</li>"
                       "<li>Проверка доступности прокси-серверов</li>"
                       "<li>Управление списками прокси (импорт/экспорт)</li>"
                       "<li>Сетевые инструменты (DNS, IP)</li>"
                       "<li>Тёмная и светлая темы интерфейса</li>"
                       "</ul>"
                       "<p>Используемые технологии:</p>"
                       "<ul>"
                       "<li>Python 3 + PyQt6</li>"
                       "<li>Windows Registry API</li>"
                       "<li>Requests для проверки прокси</li>"
                       "</ul>"
                       "<p>© 2026-2026 AProxy Manager. Все права сохранены.</p>")
    
    def log_message(self, message):
        """Добавление сообщения в журнал"""
        if not self.log_text:
            return
            
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.append(f"[{timestamp}] {message}")
        
        # Прокрутка вниз
        scrollbar = self.log_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
    
    def closeEvent(self, event):
        """Обработка закрытия приложения"""
        # Автоматическое отключение прокси при выходе
        if self.auto_disable and self.auto_disable.isChecked():
            enabled, _ = self.system_proxy.get_current_proxy()
            if enabled:
                reply = QMessageBox.question(self, "Отключение прокси",
                                           "У вас включен прокси.\n"
                                           "Отключить его перед выходом?",
                                           QMessageBox.StandardButton.Yes | 
                                           QMessageBox.StandardButton.No |
                                           QMessageBox.StandardButton.Cancel)
                
                if reply == QMessageBox.StandardButton.Cancel:
                    event.ignore()
                    return
                elif reply == QMessageBox.StandardButton.Yes:
                    self.system_proxy.disable_proxy()
                    self.log_message("Прокси отключен при закрытии программы")
        
        if self.proxy_checker and self.proxy_checker.isRunning():
            self.proxy_checker.terminate()
            self.proxy_checker.wait()
        
        self.save_settings()
        self.log_message("Приложение закрыто")
        event.accept()


def main():
    # Проверка прав администратора (опционально, но рекомендуется для системного прокси)
    try:
        is_admin = ctypes.windll.shell32.IsUserAnAdmin()
    except:
        is_admin = False
    
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setApplicationName("AProxy Manager")
    app.setApplicationVersion("0.0.18")
    app.setWindowIcon(QIcon('icon.ico'))

    window = ProxyManagerApp()
    window.show()
    
    if not is_admin:
        # Предупреждение о правах администратора
        QMessageBox.information(window, "Информация", 
                             "Для полного контроля над системным прокси рекомендуется\n"
                             "запускать программу от имени администратора.\n\n"
                             "Текущие функции могут работать с ограничениями.")
    
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
