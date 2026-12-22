"""Consistent, high-contrast alert checkboxes regardless of OS theme."""

from .resources import asset_path


def alert_checkbox_style():
    tick = asset_path("checkbox-tick.svg").as_posix()
    return f"""
QCheckBox {{
    spacing: 7px;
}}
QCheckBox#rarityChoice {{
    spacing: 0px;
}}
QCheckBox::indicator {{
    width: 16px; height: 16px;
    border: 2px solid #d0c4cf;
    border-radius: 4px;
    background: #202029;
}}
QCheckBox::indicator:hover, QCheckBox::indicator:focus {{
    border-color: #fff0f5;
}}
QCheckBox::indicator:checked {{
    background: #b52d50;
    border-color: #ffd0dc;
    image: url("{tick}");
}}
QCheckBox::indicator:checked:hover, QCheckBox::indicator:checked:focus {{
    border-color: #ffffff;
    background: #c43c5c;
}}
QCheckBox::indicator:disabled {{
    border-color: #817783;
    background: #2c2830;
}}
QCheckBox::indicator:checked:disabled {{
    border-color: #a38e9c;
    background: #774353;
    image: url("{tick}");
}}
"""
