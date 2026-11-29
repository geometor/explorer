"""Main Flask application for the GEOMETOR explorer.

This module initializes the Flask app, configures logging, and defines API routes
for interacting with the geometric model. It handles model creation, modification,
analysis, and persistence.
"""

from __future__ import annotations

import os
import tempfile

import sympy as sp
from flask import Flask, Response, jsonify, render_template, request
from geometor.divine.golden.chains import find_chains_in_sections, unpack_chains
from geometor.divine.golden.groups import (
    group_sections_by_points,
    group_sections_by_size,
)
from geometor.explorer.serialize import to_browser_dict
from geometor.model.sections import Section

from geometor.divine import register_divine_hook
from geometor.model import Model, load_model

from .log import configure_logging

app = Flask(__name__)
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
app.config["TEMPLATES_AUTO_RELOAD"] = True


@app.after_request
def _disable_html_cache(response: Response) -> Response:
    """Prevent browsers from holding stale index.html templates across reloads."""
    if response.mimetype == "text/html":
        response.headers["Cache-Control"] = "no-store"
    return response

configure_logging(app)

model = None
ANALYSIS_ENABLED = True

CONSTRUCTIONS_DIR = "./constructions"
os.makedirs(CONSTRUCTIONS_DIR, exist_ok=True)


def new_model(template: str = "default") -> None:
    """Create a new model based on a template.

    Args:
        template: The name of the template to use ('default', 'blank', 'equidistant').

    """
    global model
    model = Model("new", logger=app.logger)
    if ANALYSIS_ENABLED:
        register_divine_hook(model)
    else:
        model.set_analysis_hook(None)

    if template == "blank":
        pass
    elif template == "equidistant":
        model.set_point(-sp.S(1) / 2, 0, classes=["given"])
        model.set_point(sp.S(1) / 2, 0, classes=["given"])
    else:  # default
        model.set_point(0, 0, classes=["given"])
        model.set_point(1, 0, classes=["given"])


def run() -> None:
    """Run the Flask application."""
    app.debug = True
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true" or not app.debug:
        new_model()
    app.run(debug=True, port=4444)


@app.route("/")
def index() -> str:
    """Render the main index page."""
    return render_template("index.html", analysis_enabled=ANALYSIS_ENABLED)


@app.route("/api/model", methods=["GET"])
def get_model() -> Response:
    """Return the complete model data.

    Returns:
        JSON response containing the serialized model data.

    """
    return jsonify(to_browser_dict(model))


@app.route("/api/analysis/toggle", methods=["POST"])
def toggle_analysis() -> Response:
    """Toggle the analysis hook enabled state."""
    global ANALYSIS_ENABLED
    ANALYSIS_ENABLED = not ANALYSIS_ENABLED
    if ANALYSIS_ENABLED:
        register_divine_hook(model)
    else:
        model.set_analysis_hook(None)
    return jsonify({"analysis_enabled": ANALYSIS_ENABLED})


@app.route("/api/model/save", methods=["POST"])
def save_model_endpoint() -> tuple[Response, int] | Response:
    """Save the current model to a file.

    Expects a JSON payload with a 'filename' key.

    Returns:
        JSON response indicating success or failure.

    """
    data = request.get_json()
    filename = data.get("filename")
    if filename:
        if ".." in filename or "/" in filename:
            return jsonify({"success": False, "message": "Invalid filename."}), 400

        file_path = os.path.join(CONSTRUCTIONS_DIR, filename)
        model.save(file_path)
        app.logger.info(f"Model saved to {file_path}")
        return jsonify({"success": True, "message": f"Model saved to {file_path}"})
    return jsonify({"success": False, "message": "No filename provided."}), 400


@app.route("/api/model/load", methods=["POST"])
def load_model_endpoint() -> tuple[Response, int] | Response:
    """Load a model from file content or filename.

    Expects a JSON payload with either 'content' or 'filename'.

    Returns:
        JSON response containing the serialized model data.

    """
    global model
    data = request.get_json()

    if "content" in data:
        content = data.get("content")
        with tempfile.NamedTemporaryFile(
            mode="w", delete=False, suffix=".json", dir=CONSTRUCTIONS_DIR
        ) as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        try:
            model = load_model(tmp_path, logger=app.logger)
            app.logger.info(f"Model loaded from temp file: {tmp_path}")
            if ANALYSIS_ENABLED:
                register_divine_hook(model)
            else:
                model.set_analysis_hook(None)
        finally:
            os.remove(tmp_path)

        return jsonify(to_browser_dict(model))

    elif "filename" in data:
        filename = data.get("filename")
        if ".." in filename or "/" in filename:
            return jsonify({"success": False, "message": "Invalid filename."}), 400

        file_path = os.path.join(CONSTRUCTIONS_DIR, filename)
        if os.path.exists(file_path):
            model = load_model(file_path, logger=app.logger)
            app.logger.info(f"Model loaded from {file_path}")
            if ANALYSIS_ENABLED:
                register_divine_hook(model)
            else:
                model.set_analysis_hook(None)
            return jsonify(to_browser_dict(model))
        else:
            return jsonify({"success": False, "message": "File not found."}), 404

    return jsonify(
        {"success": False, "message": "No content or filename provided."}
    ), 400


@app.route("/api/constructions", methods=["GET"])
def list_constructions() -> Response:
    """List available construction files.

    Returns:
        JSON response containing a list of filenames.

    """
    files = [f for f in os.listdir(CONSTRUCTIONS_DIR) if f.endswith(".json")]
    return jsonify(files)


@app.route("/api/model/new", methods=["POST"])
def new_model_endpoint() -> Response:
    """Create a new model.

    Expects a JSON payload with an optional 'template' key.

    Returns:
        JSON response containing the serialized new model.

    """
    data = request.get_json()
    template = data.get("template", "default")
    new_model(template)
    return jsonify(to_browser_dict(model))


@app.route("/api/construct/line", methods=["POST"])
def construct_line() -> tuple[Response, int] | Response:
    """Construct a line between two points.

    Expects a JSON payload with:
    - pt1 (str): ID of the first point.
    - pt2 (str): ID of the second point.

    Returns:
        JSON response containing the updated model data.

    """
    try:
        data = request.get_json()
        pt1_ID = data.get("pt1")
        pt2_ID = data.get("pt2")

        pt1 = model.get_element_by_ID(pt1_ID)
        pt2 = model.get_element_by_ID(pt2_ID)

        if pt1 and pt2:
            model.construct_line(pt1, pt2)

        return jsonify(to_browser_dict(model))
    except Exception as e:
        app.logger.exception(f"Error in construct_line: {e}")
        return jsonify(
            {"success": False, "message": "An unexpected error occurred."}
        ), 500


@app.route("/api/construct/circle", methods=["POST"])
def construct_circle() -> tuple[Response, int] | Response:
    """Construct a circle from a center point to a radius point.

    Expects a JSON payload with:
    - pt1 (str): ID of the center point.
    - pt2 (str): ID of the radius point.

    Returns:
        JSON response containing the updated model data.

    """
    try:
        data = request.get_json()
        pt1_ID = data.get("pt1")
        pt2_ID = data.get("pt2")

        pt1 = model.get_element_by_ID(pt1_ID)
        pt2 = model.get_element_by_ID(pt2_ID)

        if pt1 and pt2:
            model.construct_circle(pt1, pt2)

        return jsonify(to_browser_dict(model))
    except Exception as e:
        app.logger.exception(f"Error in construct_circle: {e}")
        return jsonify(
            {"success": False, "message": "An unexpected error occurred."}
        ), 500


@app.route("/api/construct/perpendicular_bisector", methods=["POST"])
def construct_perpendicular_bisector() -> tuple[Response, int] | Response:
    """Construct a perpendicular bisector between two points.

    Expects a JSON payload with:
    - pt1 (str): ID of the first point.
    - pt2 (str): ID of the second point.

    Returns:
        JSON response containing the updated model data.

    """
    try:
        data = request.get_json()
        pt1_ID = data.get("pt1")
        pt2_ID = data.get("pt2")

        pt1 = model.get_element_by_ID(pt1_ID)
        pt2 = model.get_element_by_ID(pt2_ID)

        if pt1 and pt2:
            c1 = model.construct_circle(pt1, pt2, guide=True)
            c2 = model.construct_circle(pt2, pt1, guide=True)

            intersections = c1.intersection(c2)
            intersection_points = []
            for pt in intersections:
                new_pt = model.set_point(pt.x, pt.y, guide=True)
                intersection_points.append(new_pt)

            if len(intersection_points) == 2:
                model.construct_line(
                    intersection_points[0],
                    intersection_points[1],
                    classes=["bisector"],
                    guide=False,
                )

        return jsonify(to_browser_dict(model))
    except Exception as e:
        app.logger.exception(f"Error in construct_perpendicular_bisector: {e}")
        return jsonify(
            {"success": False, "message": "An unexpected error occurred."}
        ), 500


@app.route("/api/construct/angle_bisector", methods=["POST"])
def construct_angle_bisector() -> tuple[Response, int] | Response:
    """Construct an angle bisector.

    Expects a JSON payload with:
    - pt1 (str): ID of a point on the first ray.
    - vertex (str): ID of the vertex point.
    - pt3 (str): ID of a point on the second ray.

    Returns:
        JSON response containing the updated model data.

    """
    try:
        data = request.get_json()
        pt1_ID = data.get("pt1")
        vertex_ID = data.get("vertex")
        pt3_ID = data.get("pt3")

        pt1 = model.get_element_by_ID(pt1_ID)
        vertex = model.get_element_by_ID(vertex_ID)
        pt3 = model.get_element_by_ID(pt3_ID)

        if pt1 and vertex and pt3:
            # 1. guide circle
            guide_circle = model.construct_circle(vertex, pt1, guide=True)

            # 2. guide line
            guide_line = model.construct_line(vertex, pt3, guide=True)

            # 3. intersection
            intersections = guide_circle.intersection(guide_line)

            # 4. find the correct intersection point on the ray from vertex to pt3
            vec_v_pt3 = pt3 - vertex
            correct_intersection = None
            for i_pt in intersections:
                vec_v_i = i_pt - vertex
                if vec_v_i.dot(vec_v_pt3) > 0:
                    correct_intersection = i_pt
                    break

            if correct_intersection:
                new_pt = model.set_point(
                    correct_intersection.x, correct_intersection.y, guide=True
                )

                # 5. perpendicular bisector
                c1 = model.construct_circle(pt1, new_pt, guide=True)
                c2 = model.construct_circle(new_pt, pt1, guide=True)

                intersections_perp = c1.intersection(c2)
                intersection_points_perp = []
                for pt in intersections_perp:
                    new_pt_perp = model.set_point(pt.x, pt.y, guide=True)
                    intersection_points_perp.append(new_pt_perp)

                if len(intersection_points_perp) == 2:
                    model.construct_line(
                        intersection_points_perp[0],
                        intersection_points_perp[1],
                        classes=["bisector"],
                        guide=False,
                    )

        return jsonify(to_browser_dict(model))
    except Exception as e:
        app.logger.exception(f"Error in construct_angle_bisector: {e}")
        return jsonify(
            {"success": False, "message": "An unexpected error occurred."}
        ), 500


@app.route("/api/construct/point", methods=["POST"])
def construct_point() -> tuple[Response, int] | Response:
    """Construct a point at specified coordinates.

    Expects a JSON payload with:
    - x (str): The x-coordinate expression.
    - y (str): The y-coordinate expression.

    Returns:
        JSON response containing the updated model data or an error message.

    """
    data = request.get_json()
    x_str = data.get("x")
    y_str = data.get("y")

    if x_str is not None and y_str is not None:
        try:
            # Let the model handle the conversion from string
            model.set_point(x_str, y_str, classes=["given"])
        except Exception as e:
            app.logger.error(f"Error creating point with x='{x_str}', y='{y_str}': {e}")
            return jsonify(
                {"success": False, "message": f"Invalid expression: {e}"}
            ), 400

    return jsonify(to_browser_dict(model))


@app.route("/api/construct/polynomial", methods=["POST"])
def construct_polynomial() -> tuple[Response, int] | Response:
    """Construct a polynomial curve.

    Expects a JSON payload with:
    - coeffs (str): Comma-separated string of coefficients.

    Returns:
        JSON response containing the updated model data or an error message.

    """
    data = request.get_json()
    coeffs_str = data.get("coeffs")

    if coeffs_str:
        try:
            # Convert comma-separated string to a list of strings
            coeffs = [c.strip() for c in coeffs_str.split(",")]
            model.add_poly(coeffs)
        except Exception as e:
            app.logger.error(
                f"Error creating polynomial with coeffs='{coeffs_str}': {e}"
            )
            return jsonify(
                {
                    "success": False,
                    "message": f"Invalid expression for coefficients: {e}",
                }
            ), 400

    return jsonify(to_browser_dict(model))


@app.route("/api/model/delete", methods=["POST"])
def delete_element() -> tuple[Response, int] | Response:
    """Delete an element and its dependents from the model.

    Expects a JSON payload with an 'ID' key.

    Returns:
        JSON response containing the updated model data.

    """
    data = request.get_json()
    ID = data.get("ID")

    if not ID:
        return jsonify({"error": "Element ID is required."}), 400

    model.delete_element(ID)

    return jsonify(to_browser_dict(model))


@app.route("/api/model/dependents", methods=["GET"])
def get_dependents_endpoint() -> tuple[Response, int] | Response:
    """Return a list of dependent elements for a given element ID.

    Args:
        ID: The ID of the element (passed as query parameter).

    Returns:
        JSON response containing a list of dependent element IDs.

    """
    ID = request.args.get("ID")
    if not ID:
        return jsonify({"error": "Element ID is required."}), 400

    dependents = model.get_dependents(ID)
    dependent_IDs = [el.ID for el in dependents]

    return jsonify(dependent_IDs)


@app.route("/api/model/edit", methods=["POST"])
def edit_element() -> tuple[Response, int] | Response:
    """Update the class and guide status of an element.

    Expects a JSON payload with 'ID', 'classes', and 'guide'.

    Returns:
        JSON response containing the updated model data.

    """
    try:
        data = request.get_json()
        ID = data.get("ID")
        classes = data.get("classes", "")
        guide = data.get("guide", False)

        if not ID:
            return jsonify(
                {"success": False, "message": "Element ID is required."}
            ), 400

        element = model.get_element_by_ID(ID)

        if element:
            # Process classes string into a set for the model
            model[element].classes = {
                c.strip() for c in classes.split(",") if c.strip()
            }
            model[element].guide = guide

        return jsonify(to_browser_dict(model))
    except Exception as e:
        app.logger.exception(f"Error in edit_element: {e}")
        return jsonify(
            {"success": False, "message": "An unexpected error occurred."}
        ), 500


@app.route("/api/set/segment", methods=["POST"])
def set_segment() -> tuple[Response, int] | Response:
    """Define a segment between two points.

    Expects a JSON payload with:
    - points (list): A list of 2 point IDs.

    Returns:
        JSON response containing the updated model data.

    """
    try:
        data = request.get_json()
        points_IDs = data.get("points", [])
        points = [model.get_element_by_ID(ID) for ID in points_IDs]
        if len(points) == 2 and all(points):
            model.set_segment(*points)
        elif len(points_IDs) == 2:
            app.logger.error(
                f"Could not find one or more points for segment: {points_IDs}"
            )
        return jsonify(to_browser_dict(model))
    except Exception as e:
        app.logger.exception(f"Error in set_segment: {e}")
        return jsonify(
            {"success": False, "message": "An unexpected error occurred."}
        ), 500


@app.route("/api/set/section", methods=["POST"])
def set_section() -> tuple[Response, int] | Response:
    """Define a section (collinear sequence) of points.

    Expects a JSON payload with:
    - points (list): A list of 3 point IDs.

    Returns:
        JSON response containing the updated model data.

    """
    try:
        data = request.get_json()
        points = [model.get_element_by_ID(ID) for ID in data.get("points", [])]
        if len(points) == 3:
            model.set_section(points)
        return jsonify(to_browser_dict(model))
    except Exception as e:
        app.logger.exception(f"Error in set_section: {e}")
        return jsonify(
            {"success": False, "message": "An unexpected error occurred."}
        ), 500


@app.route("/api/set/polygon", methods=["POST"])
def set_polygon() -> tuple[Response, int] | Response:
    """Define a polygon from a list of points.

    Expects a JSON payload with:
    - points (list): A list of point IDs (at least 3).

    Returns:
        JSON response containing the updated model data.

    """
    try:
        data = request.get_json()
        points = [model.get_element_by_ID(ID) for ID in data.get("points", [])]
        if len(points) >= 3:
            model.set_polygon(points)
        return jsonify(to_browser_dict(model))
    except Exception as e:
        app.logger.exception(f"Error in set_polygon: {e}")
        return jsonify(
            {"success": False, "message": "An unexpected error occurred."}
        ), 500


def get_golden_sections() -> list[Section]:
    """Retrieve golden sections from the model.

    Returns:
        list[Section]: A list of Section objects that are golden sections.

    """
    golden_sections = []
    for key, val in model.items():
        if isinstance(key, Section) and "golden" in val.classes:
            key.ID = val.ID
            golden_sections.append(key)
    return golden_sections


@app.route("/api/groups/by_size", methods=["GET"])
def get_groups_by_size() -> Response:
    """Group golden sections by their size (length ratio).

    Returns:
        JSON response mapping size values to lists of section IDs.

    """
    sections = get_golden_sections()
    groups = group_sections_by_size(sections)
    app.logger.info(f"Found {len(groups)} groups by size")

    result = {}
    for size, section_list in groups.items():
        size_str = str(size.evalf(6))
        result[size_str] = [section.ID for section in section_list]

    return jsonify(result)


@app.route("/api/groups/by_point", methods=["GET"])
def get_groups_by_point() -> Response:
    """Group golden sections by the points they contain.

    Returns:
        JSON response mapping point IDs to lists of section IDs.

    """
    sections = get_golden_sections()
    groups = group_sections_by_points(sections)
    app.logger.info(f"Found {len(groups)} groups by point")

    result = {}
    for point, section_list in groups.items():
        point_id = model[point].ID
        result[point_id] = [section.ID for section in section_list]

    return jsonify(result)


@app.route("/api/groups/by_chain", methods=["GET"])
def get_groups_by_chain() -> Response:
    """Group golden sections by chains (connected sequences).

    Returns:
        JSON response containing a list of chains, where each chain has a name and
        a list of section IDs.

    """
    sections = get_golden_sections()
    chain_tree = find_chains_in_sections(sections)
    chains = unpack_chains(chain_tree)
    app.logger.info(f"Found {len(chains)} chains")

    result = []
    for i, chain in enumerate(chains):
        result.append(
            {
                "name": f"Chain {i + 1}",
                "sections": [section.ID for section in chain.sections],
            }
        )

    return jsonify(result)


def process_cli_command(model: Model, command: str) -> dict:
    """Parse and execute a single command string.

    Args:
        model: The model instance to operate on.
        command: The command string to execute.

    Returns:
        dict: A dictionary containing 'success' (bool) and 'message' (str).
    """
    import re
    command = command.strip()
    if not command:
        return {"success": True, "message": ""}

    # Point: A = 0, 0 or A = 1/2, sqrt(3)/2 (exact symbolic strings)
    if match := re.match(r"^([A-Za-z0-9_]+)\s*=\s*([^,]+?)\s*,\s*([^,]+)$", command):
        label, x_expr, y_expr = match.groups()
        try:
            model.set_point(x_expr.strip(), y_expr.strip(), ID=label, classes=["given"])
            return {"success": True, "message": f"Created point {label} at ({x_expr.strip()}, {y_expr.strip()})"}
        except Exception as e:
            return {"success": False, "message": f"Error creating point: {e}"}

    # Auto-Label Point: * 0, 0 or * 1/2, sqrt(3)/2 (exact symbolic strings)
    if match := re.match(r"^\*\s*([^,]+?)\s*,\s*([^,]+)$", command):
        x_expr, y_expr = match.groups()
        try:
            pt = model.set_point(x_expr.strip(), y_expr.strip(), classes=["given"])
            return {"success": True, "message": f"Created point {model[pt].ID} at ({x_expr.strip()}, {y_expr.strip()})"}
        except Exception as e:
            return {"success": False, "message": f"Error creating point: {e}"}

    # Line: [ A B ]
    if match := re.match(r"^\[\s*([A-Za-z0-9_]+)\s+([A-Za-z0-9_]+)\s*\]$", command):
        pt1, pt2 = match.groups()
        try:
            model.construct_line_by_IDs(pt1, pt2)
            return {"success": True, "message": f"Created line [{pt1} {pt2}]"}
        except Exception as e:
            return {"success": False, "message": f"Error creating line: {e}"}

    # Circle: ( A B )
    if match := re.match(r"^\(\s*([A-Za-z0-9_]+)\s+([A-Za-z0-9_]+)\s*\)$", command):
        pt1, pt2 = match.groups()
        try:
            model.construct_circle_by_IDs(pt1, pt2)
            return {"success": True, "message": f"Created circle ({pt1} {pt2})"}
        except Exception as e:
            return {"success": False, "message": f"Error creating circle: {e}"}

    # Polygon: < A B C >
    if match := re.match(r"^<\s*([A-Za-z0-9\s]+?)\s*>$", command):
        pts = match.group(1).split()
        if len(pts) >= 3:
            try:
                model.set_polygon_by_IDs(pts)
                return {"success": True, "message": f"Created polygon < {' '.join(pts)} >"}
            except Exception as e:
                return {"success": False, "message": f"Error creating polygon: {e}"}
        else:
            return {"success": False, "message": "Polygon requires at least 3 points"}

    # Linear Division: / A B ... /
    if match := re.match(r"^/\s*([A-Za-z0-9\s]+?)\s*/$", command):
        pts = match.group(1).split()
        if len(pts) == 2:
            # Segment
            try:
                model.set_segment_by_IDs(pts[0], pts[1])
                return {"success": True, "message": f"Created segment / {pts[0]} {pts[1]} /"}
            except Exception as e:
                return {"success": False, "message": f"Error creating segment: {e}"}
        elif len(pts) == 3:
            # Section
            try:
                model.set_section_by_IDs(pts)
                return {"success": True, "message": f"Created section / {' '.join(pts)} /"}
            except Exception as e:
                return {"success": False, "message": f"Error creating section: {e}"}
        else:
            return {"success": False, "message": "Linear division requires 2 or 3 points"}

    # Wedge: < A B E )
    if match := re.match(r"^<\s*([A-Za-z0-9\s]+?)\s*\)$", command):
        pts = match.group(1).split()
        if len(pts) == 3:
            try:
                model.set_wedge_by_IDs(pts[0], pts[1], pts[1], pts[2])
                return {"success": True, "message": f"Created wedge < {pts[0]} {pts[1]} {pts[2]} )"}
            except Exception as e:
                return {"success": False, "message": f"Error creating wedge: {e}"}
        else:
            return {"success": False, "message": "Wedge requires 3 points"}

    return {"success": False, "message": f"Unknown command: {command}"}


@app.route("/api/cli/command", methods=["POST"])
def cli_command_endpoint() -> tuple[Response, int] | Response:
    """Execute a CLI command.

    Expects a JSON payload with:
    - command (str): The command string.

    Returns:
        JSON response with result and updated model.
    """
    try:
        data = request.get_json()
        command = data.get("command")
        
        if not command:
            return jsonify({"success": False, "message": "No command provided"}), 400

        result = process_cli_command(model, command)
        
        response_data = {
            "success": result["success"],
            "message": result["message"],
            **to_browser_dict(model)
        }
        return jsonify(response_data)
        
    except Exception as e:
        app.logger.exception(f"Error executing CLI command: {e}")
        return jsonify(
            {"success": False, "message": "An unexpected error occurred."}
        ), 500


if __name__ == "__main__":
    run()
