# Camera Visibility Bindings (Blender Add-on)

This add-on lets you control object/collection visibility and world settings based on the active scene camera.

It supports:
- Multiple cameras in a scene.
- Multiple bindings per object/collection.
- Positive bindings (include list): visible only for these cameras.
- Negative bindings (exclude list): hidden for these cameras.
- General objects (lights, meshes, empties, etc.) and collections.
- World switching with a default world plus per-camera world overrides.

Rule precedence:
- Exclude list wins over include list.

## Install

1. Zip the `camera_visibility_bindings` folder.
2. In Blender: `Edit > Preferences > Add-ons > Install...`
3. Select the zip file and enable **Camera Visibility Bindings**.

## Usage

Object workflow:
1. Select an object.
2. Open `Properties > Object > Camera Visibility`.
3. Enable **Control This Object**.
4. Pick a camera in the camera picker.
5. Optional: click **Use Active Camera** to set the picker from the current active scene camera.
6. Optional: click **Bind Only Selected Camera** to make the object visible only for that camera.
7. Click **Add Include** and/or **Add Exclude** for manual list editing.

Collection workflow:
1. Open `Properties > Collection > Camera Visibility`.
2. Choose **Target Collection**, or click the picker button to use the currently selected/active collection.
3. Enable **Control This Collection**.
4. Use the same camera picker and binding buttons as object mode.

General:
1. Switch active scene camera and see visibility update.
2. When an object/collection is in "only this camera" mode, the UI shows `**` beside that included camera.

World workflow:
1. Open `Properties > World > Camera World Bindings`.
2. Enable **Enable Camera World Control**.
3. Set **Default World**.
4. Pick a camera and world, then click **Add Camera World** for camera-specific overrides.
5. Camera-specific world overrides take precedence over default world.

## Notes

- The add-on updates both `hide_viewport` and `hide_render` for objects and collections, so it works in viewport render and final render.
- The add-on can also switch `scene.world` by active camera using the world bindings panel.
- Visibility is evaluated from the active camera of the current scene.
- For performance, camera switches evaluate only camera-bound objects/collections (cached rules), not the entire scene on every update.
- For linked assets, use Library Overrides for the objects/collections you want to control. The add-on properties are marked override-editable.
