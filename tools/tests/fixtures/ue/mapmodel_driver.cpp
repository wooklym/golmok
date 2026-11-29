// g++ driver for tools/tests/test_ue_map_model.py (WP-15b map model): reads one command per stdin line, prints one result
// line. Exercises unreal/Golmok/Source/Golmok/Map/GolmokMapModel.h (and GolmokMapMath.h through it) without Unreal.
#include "Map/GolmokMapModel.h"

#include <cstdlib>
#include <iostream>
#include <limits>
#include <sstream>
#include <string>
#include <vector>

namespace
{
	namespace MM = GolmokMapMath;
	namespace MD = GolmokMapModel;

	// One number token, with Python repr()'s non-finite spellings ("nan", "inf", "-inf") matched here: istream >> double
	// rejects them, and whether strtod does depends on the C runtime (Windows CI MinGW). Same as travelmath_driver.cpp.
	double Num(std::istringstream& In)
	{
		std::string Tok;
		In >> Tok;
		if (Tok == "nan")
		{
			return std::numeric_limits<double>::quiet_NaN();
		}
		if (Tok == "inf")
		{
			return std::numeric_limits<double>::infinity();
		}
		if (Tok == "-inf")
		{
			return -std::numeric_limits<double>::infinity();
		}
		return std::strtod(Tok.c_str(), nullptr);
	}

	int Int(std::istringstream& In)
	{
		int V = 0;
		In >> V;
		return V;
	}

	MM::BBox ReadBox(std::istringstream& In)
	{
		MM::BBox B;
		B.West = Num(In);
		B.South = Num(In);
		B.East = Num(In);
		B.North = Num(In);
		return B;
	}

	MD::Frame ReadFrame(std::istringstream& In)
	{
		MD::Frame F;
		F.ViewWidth = Num(In);
		F.ViewHeight = Num(In);
		F.TexWidth = Num(In);
		F.TexHeight = Num(In);
		return F;
	}

	MD::View ReadView(std::istringstream& In)
	{
		MD::View V;
		V.Zoom = Num(In);
		V.CenterPx = Num(In);
		V.CenterPy = Num(In);
		return V;
	}

	double B2D(bool bValue) { return bValue ? 1.0 : 0.0; }

	void Print(std::ostream& Out, const std::vector<double>& Values)
	{
		bool bFirst = true;
		for (const double V : Values)
		{
			Out << (bFirst ? "" : " ") << V;
			bFirst = false;
		}
		Out << "\n";
	}

	void PrintView(std::ostream& Out, const MD::View& V) { Print(Out, {V.Zoom, V.CenterPx, V.CenterPy}); }
} // namespace

int main()
{
	std::cout.precision(17);
	std::string Line;
	while (std::getline(std::cin, Line))
	{
		std::istringstream In(Line);
		std::string Cmd;
		In >> Cmd;
		if (Cmd == "markers")
		{
			// markers <tex w s e n> <width> <height> <merc> <current> <minpx> <count> then count x (w s e n interior visited outside)
			const MM::BBox Tex = ReadBox(In);
			const int W = Int(In);
			const int H = Int(In);
			const int Merc = Int(In);
			const int Current = Int(In);
			const double MinPx = Num(In);
			const int Count = Int(In);
			std::vector<MD::ZoneInput> Zones(static_cast<std::size_t>(Count < 0 ? 0 : Count));
			for (MD::ZoneInput& Z : Zones)
			{
				Z.West = Num(In);
				Z.South = Num(In);
				Z.East = Num(In);
				Z.North = Num(In);
				Z.bInterior = Int(In) != 0;
				Z.bVisited = Int(In) != 0;
				Z.bOutsideRegion = Int(In) != 0;
			}
			std::vector<MD::Marker> Markers(Zones.size());
			MD::BuildMarkers(Tex, W, H, Merc != 0, Zones.data(), Zones.size(), Current, MinPx, Markers.data());
			std::vector<double> Row;
			for (const MD::Marker& M : Markers)
			{
				Row.insert(Row.end(), {static_cast<double>(M.Index), M.X0, M.Y0, M.X1, M.Y1, M.Cx, M.Cy, B2D(M.bValid), B2D(M.bOnTexture),
										  B2D(M.bVisited), B2D(M.bCurrent), B2D(M.bTravelable)});
			}
			Print(std::cout, Row);
		}
		else if (Cmd == "hit")
		{
			// hit <px> <py> <radius> <travelable_only> <count> then count x (x0 y0 x1 y1 valid on_texture travelable)
			const double Px = Num(In);
			const double Py = Num(In);
			const double Radius = Num(In);
			const int Only = Int(In);
			const int Count = Int(In);
			std::vector<MD::Marker> Markers(static_cast<std::size_t>(Count < 0 ? 0 : Count));
			int I = 0;
			for (MD::Marker& M : Markers)
			{
				M.Index = I++;
				M.X0 = Num(In);
				M.Y0 = Num(In);
				M.X1 = Num(In);
				M.Y1 = Num(In);
				M.Cx = 0.5 * (M.X0 + M.X1);
				M.Cy = 0.5 * (M.Y0 + M.Y1);
				M.bValid = Int(In) != 0;
				M.bOnTexture = Int(In) != 0;
				M.bTravelable = Int(In) != 0;
			}
			Print(std::cout, {static_cast<double>(MD::HitTest(Markers.data(), Markers.size(), Px, Py, Radius, Only != 0))});
		}
		else if (Cmd == "heading")
		{
			const double Yaw = Num(In);
			Print(std::cout, {MD::HeadingScreenDeg(Yaw), MD::Normalize360(Yaw)});
		}
		else if (Cmd == "player")
		{
			// player <tex w s e n> <width> <height> <merc> <lon> <lat> <yaw>
			const MM::BBox Tex = ReadBox(In);
			const int W = Int(In);
			const int H = Int(In);
			const int Merc = Int(In);
			const double Lon = Num(In);
			const double Lat = Num(In);
			const double Yaw = Num(In);
			const MD::PlayerMarker P = MD::BuildPlayer(Tex, W, H, Merc != 0, Lon, Lat, Yaw);
			Print(std::cout, {P.Px, P.Py, P.HeadingDeg, B2D(P.bValid), B2D(P.bOnTexture)});
		}
		else if (Cmd == "l2p")
		{
			const MM::BBox Tex = ReadBox(In);
			const int W = Int(In);
			const int H = Int(In);
			const int Merc = Int(In);
			const double Lon = Num(In);
			const double Lat = Num(In);
			double Px = 0.0;
			double Py = 0.0;
			const bool bIn = MM::LonLatToPixel(Tex, W, H, Merc != 0, Lon, Lat, Px, Py);
			Print(std::cout, {Px, Py, B2D(bIn)});
		}
		else if (Cmd == "p2l")
		{
			const MM::BBox Tex = ReadBox(In);
			const int W = Int(In);
			const int H = Int(In);
			const int Merc = Int(In);
			const double Px = Num(In);
			const double Py = Num(In);
			double Lon = 0.0;
			double Lat = 0.0;
			const bool bOk = MM::PixelToLonLat(Tex, W, H, Merc != 0, Px, Py, Lon, Lat);
			Print(std::cout, {Lon, Lat, B2D(bOk)});
		}
		else if (Cmd == "fit")
		{
			const MD::Frame F = ReadFrame(In);
			Print(std::cout, {MD::FitScale(F), B2D(MD::IsValidFrame(F))});
		}
		else if (Cmd == "centered")
		{
			PrintView(std::cout, MD::CenteredView(ReadFrame(In)));
		}
		else if (Cmd == "t2v" || Cmd == "v2t")
		{
			const MD::Frame F = ReadFrame(In);
			const MD::View V = ReadView(In);
			const double A = Num(In);
			const double B = Num(In);
			double X = 0.0;
			double Y = 0.0;
			const bool bOk = (Cmd == "t2v") ? MD::TextureToView(F, V, A, B, X, Y) : MD::ViewToTexture(F, V, A, B, X, Y);
			Print(std::cout, {X, Y, B2D(bOk)});
		}
		else if (Cmd == "zoomat")
		{
			const MD::Frame F = ReadFrame(In);
			const MD::View V = ReadView(In);
			const double Sx = Num(In);
			const double Sy = Num(In);
			const double Factor = Num(In);
			const double MaxZoom = Num(In);
			PrintView(std::cout, MD::ZoomAt(F, V, Sx, Sy, Factor, MaxZoom));
		}
		else if (Cmd == "pan")
		{
			const MD::Frame F = ReadFrame(In);
			const MD::View V = ReadView(In);
			const double Dx = Num(In);
			const double Dy = Num(In);
			PrintView(std::cout, MD::Pan(F, V, Dx, Dy));
		}
		else if (Cmd == "clamp")
		{
			const MD::Frame F = ReadFrame(In);
			const MD::View V = ReadView(In);
			const double MaxZoom = Num(In);
			PrintView(std::cout, MD::ClampView(F, V, MaxZoom));
		}
		else if (Cmd == "clampzoom")
		{
			const double Zoom = Num(In);
			const double MaxZoom = Num(In);
			Print(std::cout, {MD::ClampZoom(Zoom, MaxZoom)});
		}
		else
		{
			std::cout << "unknown\n";
		}
	}
	return 0;
}
