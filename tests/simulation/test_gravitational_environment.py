#Last modified by @recannon 20261128
#Tests for pyshape.simulation.gravitational_environment

import numpy as np
import pytest
import trimesh

from pyshape.simulation.gravitational_environment import gravitational_potential_and_slopes, G

RHO = 2000.0
PERIOD = 5
R_SPHERE = 500
M_SPHERE = RHO * 4.0 / 3.0 * np.pi * R_SPHERE**3

#===Helpers===
#These are ignored by pytest (not a fixture and don't start with test_)

def latitude_info(mesh):
    """Facet centroid radius and the cosine/sine of the colatitude (spin axis = z)."""
    c = mesh.triangles_center
    r = np.linalg.norm(c, axis=1)
    return r, c[:, 2] / r, np.hypot(c[:, 0], c[:, 1]) / r

def analytic_rotating_slopes(mesh, period_hr):
    """Slope of a uniformly rotating uniform sphere, evaluated at each facet centroid."""
    r, cos_t, sin_t = latitude_info(mesh)
    w = 2 * np.pi / (period_hr * 3600.0)
    g = G * RHO * mesh.volume / r**2
    return np.degrees(np.abs(np.arctan2(w**2 * r * sin_t * cos_t, g - w**2 * r * sin_t**2)))


#===Fixtures===
@pytest.fixture(scope="module")
def sphere():
    m = trimesh.creation.icosphere(subdivisions=3, radius=R_SPHERE)
    assert m.is_watertight and m.volume > 0
    return m

@pytest.fixture(scope="module")
def result_rotating(sphere):
    return gravitational_potential_and_slopes(sphere, RHO, PERIOD)

@pytest.fixture(scope="module")
def result_not_rotating(sphere):
    return gravitational_potential_and_slopes(sphere, RHO, np.inf)

#===Tests===

class TestNonRotatingSphere:
    
    def test_potential_matches_uniform_sphere_surface_value(self, result_not_rotating):
        U, _, _ = result_not_rotating
        expected = G * M_SPHERE / R_SPHERE
        assert np.all(np.abs(U / expected - 1) < 0.01)

    def test_potential_scales_linearly_with_density(self, sphere, result_not_rotating):
        U1, _, _ = result_not_rotating
        U2, _, _ = gravitational_potential_and_slopes(sphere, 2 * RHO, np.inf)
        np.testing.assert_allclose(U2, 2 * U1, rtol=1e-12)
    
    def test_slopes_are_zero(self, result_not_rotating):
        _, _, slopes = result_not_rotating
        assert slopes.max() < 1

    def test_centrifugal_potential_is_zero(self, result_not_rotating):
        _, U_cent, _ = result_not_rotating
        assert np.all(U_cent == 0)

class TestRotatingSphere:
    
    def test_matches_analytic_slopes(self, sphere, result_rotating):
        _, _, slopes = result_rotating
        expected = analytic_rotating_slopes(sphere, PERIOD)
        assert np.abs(slopes - expected).max() < 1

    def test_centrifugal_potential_matches_analytic(self, sphere, result_rotating):
        _, U_cent, _ = result_rotating
        c = sphere.triangles_center
        w = 2 * np.pi / (PERIOD * 3600.0)
        expected = 0.5 * w**2 * (c[:, 0]**2 + c[:, 1]**2)
        np.testing.assert_allclose(U_cent, expected, rtol=1e-9, atol=1e-15)