"""Repeat the full signed-layer and frame suites with the packed flyby ROM."""

from tests import test_walk_lake_frames as frames
from tests import test_walk_lake_layers_rtl as layers


class PackedFactoryFrames(frames.LakeFrameTests):
    packed = True


class PackedFactoryLayers(layers.LakeLayersRTL):
    packed = True
