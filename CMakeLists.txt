# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
cmake_minimum_required(VERSION 3.20)
project(WixGui LANGUAGES NONE)

# WiX GUI 是 Python + Qt6(PySide6) 应用，CMake 在这里只做构建/打包编排：
#   1. check  —— py_compile 语法检查
#   2. run    —— 直接启动界面
#   3. dist   —— PyInstaller 打包成单文件 exe
#
# 换解释器（本机有 3.13 带 PySide6、3.14 不带）：
#   cmake -S . -B build -G Ninja -DPython_EXECUTABLE="C:/path/to/python.exe"
#
#   cmake --build build --target check
#   cmake --build build --target run
#   cmake --build build --target dist

find_package(Python COMPONENTS Interpreter REQUIRED)

set(APP_NAME wix-gui)
set(ENTRY main.py)
set(SOURCES ${ENTRY} generator.py builder.py selftest.py test_recursive.py ui_selftest.py)

message(STATUS "Python: ${Python_EXECUTABLE} (${Python_VERSION})")

# PySide6 必须在同一个解释器里，否则界面起不来
execute_process(
    COMMAND ${Python_EXECUTABLE} -c "import PySide6; print(PySide6.__version__)"
    RESULT_VARIABLE PYSIDE_CODE
    OUTPUT_VARIABLE PYSIDE_VERSION
    OUTPUT_STRIP_TRAILING_WHITESPACE)
if(PYSIDE_CODE EQUAL 0)
    message(STATUS "PySide6: ${PYSIDE_VERSION}")
else()
    message(WARNING "该解释器没有 PySide6，请用 -DPython_EXECUTABLE 指向装了 PySide6 的 python.exe")
endif()

add_custom_target(check
    COMMAND ${Python_EXECUTABLE} -m py_compile ${SOURCES}
    WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
    COMMENT "py_compile 语法检查"
    VERBATIM)

add_custom_target(run
    COMMAND ${Python_EXECUTABLE} ${ENTRY}
    WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
    COMMENT "启动 WiX GUI"
    USES_TERMINAL)

add_custom_target(test
    COMMAND ${Python_EXECUTABLE} selftest.py
    COMMAND ${Python_EXECUTABLE} test_recursive.py
    WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
    COMMENT "端到端：wxs -> msi（含多快捷方式 + 子目录回归）"
    USES_TERMINAL)

add_custom_target(dist
    COMMAND ${Python_EXECUTABLE} tools/make_dist.py
    WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
    COMMENT "打包绿色发行目录（Python + Qt6 + WiX 全内置）"
    USES_TERMINAL)
