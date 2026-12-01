// g++ driver for tools/tests/test_ue_character_select_model.py (play plan P7): reads one command per stdin line, prints
// one result line of integers. Exercises unreal/Golmok/Source/Golmok/UI/GolmokCharacterSelectModel.h without Unreal.
// The availability of a list is a bit mask (bit i = row i available); mask -1 passes nullptr instead of an array.
#include "UI/GolmokCharacterSelectModel.h"

#include <iostream>
#include <sstream>
#include <string>

namespace
{
	namespace CS = GolmokCharacterSelectModel;

	constexpr int MaxRows = 32;

	struct Flags
	{
		bool Rows[MaxRows] = {};
		bool bNull = false;

		const bool* Data() const
		{
			return bNull ? nullptr : Rows;
		}
	};

	int Int(std::istringstream& In)
	{
		int V = 0;
		In >> V;
		return V;
	}

	Flags ReadFlags(std::istringstream& In)
	{
		Flags F;
		const int Mask = Int(In);
		F.bNull = Mask < 0;
		for (int Row = 0; Row < MaxRows && !F.bNull; ++Row)
		{
			F.Rows[Row] = ((Mask >> Row) & 1) != 0;
		}
		return F;
	}
}

int main()
{
	std::string Line;
	while (std::getline(std::cin, Line))
	{
		std::istringstream In(Line);
		std::string Cmd;
		In >> Cmd;
		if (Cmd == "sel")
		{
			const int Count = Int(In);
			const Flags F = ReadFlags(In);
			const int Index = Int(In);
			std::cout << (CS::IsSelectable(F.Data(), Count, Index) ? 1 : 0) << '\n';
		}
		else if (Cmd == "first")
		{
			const int Count = Int(In);
			const Flags F = ReadFlags(In);
			std::cout << CS::FirstAvailable(F.Data(), Count) << '\n';
		}
		else if (Cmd == "init")
		{
			const int Count = Int(In);
			const Flags F = ReadFlags(In);
			const int CurrentIndex = Int(In);
			const int DefaultIndex = Int(In);
			std::cout << CS::InitialCursor(F.Data(), Count, CurrentIndex, DefaultIndex) << '\n';
		}
		else if (Cmd == "move")
		{
			const int Count = Int(In);
			const Flags F = ReadFlags(In);
			const int Cursor = Int(In);
			const int Step = Int(In);
			std::cout << CS::MoveCursor(F.Data(), Count, Cursor, Step) << '\n';
		}
		else if (Cmd == "win")
		{
			const int Count = Int(In);
			const int Rows = Int(In);
			const int Cursor = Int(In);
			const int PreviousFirst = Int(In);
			const CS::Window W = CS::VisibleWindow(Count, Rows, Cursor, PreviousFirst);
			std::cout << W.First << ' ' << W.Rows << '\n';
		}
		else if (Cmd == "event")
		{
			const int Count = Int(In);
			const Flags F = ReadFlags(In);
			CS::State S;
			S.bOpen = Int(In) != 0;
			S.Cursor = Int(In);
			const CS::Event E = static_cast<CS::Event>(Int(In));
			const int CurrentIndex = Int(In);
			const int DefaultIndex = Int(In);
			const CS::EventResult R = CS::HandleEvent(F.Data(), Count, S, E, CurrentIndex, DefaultIndex);
			std::cout << (R.Next.bOpen ? 1 : 0) << ' ' << R.Next.Cursor << ' ' << R.Apply << '\n';
		}
		else
		{
			std::cout << "unknown\n";
		}
	}
	return 0;
}
