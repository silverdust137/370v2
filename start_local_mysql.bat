@echo off
setlocal EnableExtensions

set "ROOT=%~dp0"
set "DATA_DIR=%ROOT%.local\mysql-data"
set "RUN_DIR=%ROOT%.local\mysql-run"
set "SCHEMA_FILE=%ROOT%database\schema.sql"
set "MYSQL_PORT=3307"
set "DB_NAME=mediahive"
set "DB_USER=mediahive_app"
set "DB_PASSWORD=MediaHiveApp!2026"
set "TABLE_COUNT_FILE=%RUN_DIR%\table_count.txt"

call :resolve_mysql_binaries
if errorlevel 1 exit /b 1

if not exist "%RUN_DIR%" mkdir "%RUN_DIR%"
if not exist "%DATA_DIR%" mkdir "%DATA_DIR%"

call :ensure_mysql_running
if errorlevel 1 exit /b 1

call :ensure_database_ready
if errorlevel 1 exit /b 1

echo MediaHive local MySQL is ready on 127.0.0.1:%MYSQL_PORT%
echo Backend settings:
echo   DB_HOST=127.0.0.1
echo   DB_PORT=%MYSQL_PORT%
echo   DB_NAME=%DB_NAME%
echo   DB_USER=%DB_USER%
echo   DB_PASSWORD=%DB_PASSWORD%
exit /b 0

:resolve_mysql_binaries
if defined MYSQL_BIN (
  if exist "%MYSQL_BIN%\mysqld.exe" set "MYSQLD=%MYSQL_BIN%\mysqld.exe"
  if exist "%MYSQL_BIN%\mysql.exe" set "MYSQL=%MYSQL_BIN%\mysql.exe"
)

if not defined MYSQLD (
  for /f "delims=" %%I in ('where mysqld.exe 2^>nul') do if not defined MYSQLD set "MYSQLD=%%~fI"
)
if not defined MYSQL (
  for /f "delims=" %%I in ('where mysql.exe 2^>nul') do if not defined MYSQL set "MYSQL=%%~fI"
)

if not defined MYSQLD if exist "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe" set "MYSQLD=C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe"
if not defined MYSQL if exist "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" set "MYSQL=C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe"

if not defined MYSQLD (
  echo Could not find mysqld.exe.
  echo Install MySQL Server 8.x, add it to PATH, or set MYSQL_BIN to the MySQL bin folder.
  exit /b 1
)

if not defined MYSQL (
  echo Could not find mysql.exe.
  echo Install MySQL Server 8.x, add it to PATH, or set MYSQL_BIN to the MySQL bin folder.
  exit /b 1
)

exit /b 0

:ensure_mysql_running
call :can_connect_as_root
if not errorlevel 1 (
  echo Local MySQL already responding on 127.0.0.1:%MYSQL_PORT%
  exit /b 0
)

if not exist "%DATA_DIR%\mysql" (
  echo Initializing project-local MySQL data directory...
  "%MYSQLD%" --initialize-insecure --datadir="%DATA_DIR%" --console
  if errorlevel 1 (
    echo Failed to initialize local MySQL data directory.
    exit /b 1
  )
)

echo Starting project-local MySQL on 127.0.0.1:%MYSQL_PORT%...
start "MediaHive Local MySQL" /min "%MYSQLD%" --datadir="%DATA_DIR%" --port=%MYSQL_PORT% --bind-address=127.0.0.1 --mysqlx=0 --console

for /l %%I in (1,1,30) do (
  call :can_connect_as_root
  if not errorlevel 1 exit /b 0
  timeout /t 1 /nobreak >nul
)

echo Local MySQL did not become ready within 30 seconds.
exit /b 1

:ensure_database_ready
echo Creating database and app user if needed...
"%MYSQL%" -h 127.0.0.1 -P %MYSQL_PORT% -u root --protocol=TCP -e "CREATE DATABASE IF NOT EXISTS %DB_NAME% CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci; CREATE USER IF NOT EXISTS '%DB_USER%'@'localhost' IDENTIFIED BY '%DB_PASSWORD%'; CREATE USER IF NOT EXISTS '%DB_USER%'@'127.0.0.1' IDENTIFIED BY '%DB_PASSWORD%'; ALTER USER '%DB_USER%'@'localhost' IDENTIFIED BY '%DB_PASSWORD%'; ALTER USER '%DB_USER%'@'127.0.0.1' IDENTIFIED BY '%DB_PASSWORD%'; GRANT ALL PRIVILEGES ON %DB_NAME%.* TO '%DB_USER%'@'localhost'; GRANT ALL PRIVILEGES ON %DB_NAME%.* TO '%DB_USER%'@'127.0.0.1'; FLUSH PRIVILEGES;" >nul
if errorlevel 1 (
  echo Failed to create the local database or app user.
  exit /b 1
)

set "TABLE_COUNT=0"
"%MYSQL%" -h 127.0.0.1 -P %MYSQL_PORT% -u root --protocol=TCP -N -s -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='%DB_NAME%';" > "%TABLE_COUNT_FILE%"
if errorlevel 1 (
  echo Failed to inspect the local schema state.
  exit /b 1
)
set /p TABLE_COUNT=<"%TABLE_COUNT_FILE%"

if "%TABLE_COUNT%"=="0" (
  if not exist "%SCHEMA_FILE%" (
    echo Schema file not found: %SCHEMA_FILE%
    exit /b 1
  )
  echo Importing schema from database\schema.sql...
  type "%SCHEMA_FILE%" | "%MYSQL%" -h 127.0.0.1 -P %MYSQL_PORT% -u root --protocol=TCP
  if errorlevel 1 (
    echo Failed to import schema.
    exit /b 1
  )
) else (
  echo Schema already present in %DB_NAME%.
)

exit /b 0

:can_connect_as_root
"%MYSQL%" -h 127.0.0.1 -P %MYSQL_PORT% -u root --protocol=TCP -e "SELECT 1" >nul 2>&1
exit /b %errorlevel%
