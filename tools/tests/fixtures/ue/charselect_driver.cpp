// g++ driver for tools/tests/test_ue_character_select_model.py (play plan P7): reads one command per stdin line, prints
// one result line of integers. Exercises unreal/Golmok/Source/Golmok/UI/GolmokCharacterSelectModel.h without Unreal.
// The availability of a list is a bit mask (bit i = row i available); mask -1 passes nullptr instead of an array.
// The header reads Available[0 .. Count - 1] (its contract: Available points at Count flags) and the driver holds
// MaxRows flags, so a command with real flags and a Count above MaxRows prints "refused count" and is not run.
// J-48c (R279): every field is a whole number of int range, and a mask is -1 or 0 to 2^32 - 1 (read unsigned, so row 31
// can be available); a line whose fields are missing, not whole numbers, out of range or followed by more text prints
// "refused field" and is not run.
#include "UI/GolmokCharacterSelectModel.h"

#include <climits>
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

	/** The fields of one line; bOk turns false at the first field that is missing or not a whole number in range. */
	struct Fields
	{
		std::istringstream& In;
		bool bOk = true;

		explicit Fields(std::istringstream& Stream) : In(Stream) {}

		long long Number(long long Low, long long High)
		{
			long long V = 0;
			if (!(In >> V) || V < Low || V > High)
			{
				bOk = false;
				return 0;
			}
			return V;
		}

		int Int()
		{
			return static_cast<int>(Number(INT_MIN, INT_MAX));
		}

		Flags Mask()
		{
			Flags F;
			const long long Mask = Number(-1, 0xFFFFFFFFLL);
			F.bNull = Mask == -1;
			for (int Row = 0; Row < MaxRows && !F.bNull; ++Row)
			{
				F.Rows[Row] = ((static_cast<unsigned long long>(Mask) >> Row) & 1ULL) != 0;
			}
			return F;
		}

		/** True, after printing "refused field", when a field was bad or more text follows the last field. */
		bool Refused()
		{
			std::string Rest;
			if (bOk && !(In >> Rest))
			{
				return false;
			}
			std::cout << "refused field\n";
			return true;
		}
	};

	/** True, after printing "refused count", when Count real flags do not fit in Flags::Rows. */
	bool Refused(int Count, const Flags& F)
	{
		if (F.bNull || Count <= MaxRows)
		{
			return false;
		}
		std::cout << "refused count\n";
		return true;
	}
}

int main()
{
	std::string Line;
	while (std::getline(std::cin, Line))
	{
		std::istringstream In(Line);
		Fields Field(In);
		std::string Cmd;
		In >> Cmd;
		if (Cmd == "sel")
		{
			const int Count = Field.Int();
			const Flags F = Field.Mask();
			const int Index = Field.Int();
			if (Field.Refused() || Refused(Count, F))
			{
				continue;
			}
			std::cout << (CS::IsSelectable(F.Data(), Count, Index) ? 1 : 0) << '\n';
		}
		else if (Cmd == "first")
		{
			const int Count = Field.Int();
			const Flags F = Field.Mask();
			if (Field.Refused() || Refused(Count, F))
			{
				continue;
			}
			std::cout << CS::FirstAvailable(F.Data(), Count) << '\n';
		}
		else if (Cmd == "init")
		{
			const int Count = Field.Int();
			const Flags F = Field.Mask();
			const int CurrentIndex = Field.Int();
			const int DefaultIndex = Field.Int();
			if (Field.Refused() || Refused(Count, F))
			{
				continue;
			}
			std::cout << CS::InitialCursor(F.Data(), Count, CurrentIndex, DefaultIndex) << '\n';
		}
		else if (Cmd == "move")
		{
			const int Count = Field.Int();
			const Flags F = Field.Mask();
			const int Cursor = Field.Int();
			const int Step = Field.Int();
			if (Field.Refused() || Refused(Count, F))
			{
				continue;
			}
			std::cout << CS::MoveCursor(F.Data(), Count, Cursor, Step) << '\n';
		}
		else if (Cmd == "win")
		{
			const int Count = Field.Int();
			const int Rows = Field.Int();
			const int Cursor = Field.Int();
			const int PreviousFirst = Field.Int();
			if (Field.Refused())
			{
				continue;
			}
			const CS::Window W = CS::VisibleWindow(Count, Rows, Cursor, PreviousFirst);
			std::cout << W.First << ' ' << W.Rows << '\n';
		}
		else if (Cmd == "event")
		{
			const int Count = Field.Int();
			const Flags F = Field.Mask();
			CS::State S;
			S.bOpen = Field.Int() != 0;
			S.Cursor = Field.Int();
			const CS::Event E = static_cast<CS::Event>(Field.Int());
			const int CurrentIndex = Field.Int();
			const int DefaultIndex = Field.Int();
			if (Field.Refused() || Refused(Count, F))
			{
				continue;
			}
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
