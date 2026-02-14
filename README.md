# Camera Visibility Bindings (Blender Add-on)

This add-on lets you control object visibility based on the active scene camera.

It supports:
- Multiple cameras in a scene.
- Multiple bindings per object.
- Positive bindings (include list): object is visible only for these cameras.
- Negative bindings (exclude list): object is hidden for these cameras.
- General objects (lights, meshes, empties, etc.).

Rule precedence:
- Exclude list wins over include list.

## Install

1. Zip the `camera_visibility_bindings` folder.
2. In Blender: `Edit > Preferences > Add-ons > Install...`
3. Select the zip file and enable **Camera Visibility Bindings**.

## Usage

1. Select an object.
2. Open `Properties > Object > Camera Visibility`.
3. Enable **Control This Object**.
4. Pick a camera in the camera picker.
5. Click **Add Include** and/or **Add Exclude**.
6. Switch active scene camera and see visibility update.

## Notes

- The add-on updates both `hide_viewport` and `hide_render`, so it works in viewport render and final render.
- Visibility is evaluated from the active camera of the current scene.
- For linked assets, use Library Overrides for the objects you want to control. The add-on properties are marked override-editable.
