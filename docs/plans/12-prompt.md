# Prompt 12: corner points and arc guides by hand

The todo items from plan 09 and plan 11 ([todo.md](todo.md)):

> - Arc guides added or moved by hand (now only from *Adopt ▾ Outline*), so the corner radius can be set from the photo without the backend.
> - More kinds for the edges panel's *Add*: corner points (pin a corner by clicking), arc guides placed by hand (see *09*).

> I think "Arc guides as a group of their own..." does not need to be done. They are work together. They also show different colors to distinguish where on ends/starts and how they connect.

Answers to the planning questions:
- Which corner a click goes to: "I think it makes sense to restructure the add points floating panel a bit. Move the "Add: ..." button to the front. Then use the four buttons Top/Right/Button/Left for each type according to the active "Add: ..." button selection. If in "edge point" mode, it uses the directions for edge points and shows their count, for "bend guide" it likely uses the same directions but uses the counts from the bend guide points. For the new corner points it should update the button texts to account for the corners (top left / TL, ...) and add the counts there. It should also advance as the second options suggests. I also think there should be some logic to block adding new/more points for corners where there already is a point as this doesn't make sense at this point."
- Scope: all phases.
