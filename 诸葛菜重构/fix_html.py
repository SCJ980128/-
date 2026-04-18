# -*- coding: utf-8 -*-
"""Fix index.html: pomodoro preset buttons and modal focus presets"""
import os

filepath = os.path.join(os.path.dirname(__file__), 'frontend', 'index.html')
with open(filepath, 'r', encoding='utf-8') as f:
    content = f.read()

# === Fix 1: Main panel preset buttons ===
old_presets = '''                    <div class="pomodoro-presets" id="pomodoro-presets">\r
                        <button type="button" class="pomodoro-preset active" data-minutes="25">25 分钟</button>\r
                        <button type="button" class="pomodoro-preset" data-minutes="30">30 分钟</button>\r
                        <button type="button" class="pomodoro-preset" data-minutes="45">45 分钟</button>\r
                        <button type="button" class="pomodoro-preset" data-minutes="50">50 分钟</button>\r
                    </div>'''

new_presets = '''                    <div class="pomodoro-presets" id="pomodoro-presets">\r
                        <button type="button" class="pomodoro-preset active" data-mode="focus" data-minutes="25">25 分钟</button>\r
                        <button type="button" class="pomodoro-preset" data-mode="focus" data-minutes="5">5 分钟</button>\r
                        <button type="button" class="pomodoro-preset" data-mode="focus" data-minutes="30">30 分钟</button>\r
                        <button type="button" class="pomodoro-preset" data-mode="focus" data-minutes="45">45 分钟</button>\r
                        <button type="button" class="pomodoro-preset" data-mode="focus" data-minutes="50">50 分钟</button>\r
                        <button type="button" class="pomodoro-preset" data-mode="short-break" data-minutes="5">5 分钟短休息</button>\r
                        <button type="button" class="pomodoro-preset" data-mode="long-break" data-minutes="15">15 分钟长休息</button>\r
                    </div>'''

if old_presets in content:
    content = content.replace(old_presets, new_presets)
    print("OK: Fixed main panel preset buttons")
else:
    print("WARN: Main panel presets not found, trying without \\r")
    old_presets = old_presets.replace('\r\n', '\n').replace('\r', '')
    new_presets = new_presets.replace('\r\n', '\n').replace('\r', '')
    if old_presets in content:
        content = content.replace(old_presets, new_presets)
        print("OK: Fixed main panel preset buttons (LF)")
    else:
        print("ERROR: Could not find main panel presets")

# === Fix 2: Modal mode tabs - add focus presets ===
old_modal = '''            <!-- 模式切换 tabs -->\r
            <div class="pfm-mode-tabs">\r
                <button type="button" class="pfm-mode-tab active" data-mode="focus" data-minutes="25">工作 25分钟</button>\r
                <button type="button" class="pfm-mode-tab" data-mode="short-break" data-minutes="5">短休息 5分钟</button>\r
                <button type="button" class="pfm-mode-tab" data-mode="long-break" data-minutes="15">长休息 15分钟</button>\r
            </div>'''

new_modal = '''            <!-- 模式切换 tabs -->\r
            <div class="pfm-mode-tabs">\r
                <button type="button" class="pfm-mode-tab active" data-mode="focus" data-minutes="25">专注</button>\r
                <button type="button" class="pfm-mode-tab" data-mode="short-break" data-minutes="5">短休息 5分钟</button>\r
                <button type="button" class="pfm-mode-tab" data-mode="long-break" data-minutes="15">长休息 15分钟</button>\r
            </div>\r
            <!-- 专注时长预设（仅专注模式下可见） -->\r
            <div class="pfm-focus-presets" id="pfm-focus-presets">\r
                <button type="button" class="pfm-focus-preset active" data-minutes="25">25分钟</button>\r
                <button type="button" class="pfm-focus-preset" data-minutes="5">5分钟</button>\r
                <button type="button" class="pfm-focus-preset" data-minutes="30">30分钟</button>\r
                <button type="button" class="pfm-focus-preset" data-minutes="45">45分钟</button>\r
                <button type="button" class="pfm-focus-preset" data-minutes="50">50分钟</button>\r
            </div>'''

if old_modal in content:
    content = content.replace(old_modal, new_modal)
    print("OK: Fixed modal mode tabs")
else:
    print("WARN: Modal tabs not found, trying without \\r")
    old_modal = old_modal.replace('\r\n', '\n').replace('\r', '')
    new_modal = new_modal.replace('\r\n', '\n').replace('\r', '')
    if old_modal in content:
        content = content.replace(old_modal, new_modal)
        print("OK: Fixed modal mode tabs (LF)")
    else:
        print("ERROR: Could not find modal mode tabs")

with open(filepath, 'w', encoding='utf-8') as f:
    f.write(content)

print("Done!")
